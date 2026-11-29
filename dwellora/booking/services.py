"""Transactional reservation operations.

Availability is rechecked while the resource row is locked. Callers must use
these services rather than creating ReservationAllocation rows directly.
"""
import calendar
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .inventory_models import (
    AccommodationType,
    BookableResource,
    Reservation,
    ReservationAllocation,
    ReservationStatusEvent,
    ReservationBlock,
)


BLOCKING_STATUSES = (Reservation.Status.HELD, Reservation.Status.CONFIRMED)


def can_manage_listing(actor, listing):
    """Return whether an account has current authority to manage this listing."""
    if not getattr(actor, "is_authenticated", False):
        return False
    if getattr(actor, "is_staff", False):
        return True
    if listing.lister_id == actor.pk:
        return listing.has_current_authority()
    authorization = listing.authorization
    return bool(
        authorization
        and authorization.lister_id == actor.pk
        and authorization.is_current()
    )



def _current_listing_contact(listing):
    """Return the currently authorised human managing a listing, if any."""
    authorization = listing.authorization
    if authorization is not None:
        return authorization.lister if authorization.is_current() else None
    return listing.lister if listing.has_current_authority() else None


def _notify_status_event(reservation, status_event, recipient, event_type):
    """Persist a private status notification in the caller's transaction."""
    if recipient is None or recipient.pk == getattr(status_event, "actor_id", None):
        return
    from .messaging_models import ReservationNotification

    ReservationNotification.objects.get_or_create(
        recipient=recipient,
        reservation=reservation,
        status_event=status_event,
        event_type=event_type,
    )


def calculate_reservation_quote(accommodation_type, start_date, end_date, quantity=1):
    """Calculate a server-side price snapshot using the type's published price."""
    if end_date <= start_date:
        raise ValidationError({"end_date": "End date must be after start date."})
    if quantity < 1:
        raise ValidationError({"quantity": "Quantity must be at least one."})

    pricing_unit = accommodation_type.pricing_unit
    if pricing_unit == AccommodationType.PricingUnit.NIGHT:
        units = (end_date - start_date).days
    elif pricing_unit == AccommodationType.PricingUnit.MONTH:
        units = (end_date.year - start_date.year) * 12 + end_date.month - start_date.month
        start_is_month_end = start_date.day == calendar.monthrange(start_date.year, start_date.month)[1]
        end_is_month_end = end_date.day == calendar.monthrange(end_date.year, end_date.month)[1]
        is_full_month_period = start_date.day == end_date.day or (start_is_month_end and end_is_month_end)
        if units < 1 or not is_full_month_period:
            raise ValidationError({
                "end_date": "Monthly reservations must cover one or more complete calendar months."
            })
    else:
        # Academic-term and fixed-total prices represent one quoted stay.
        units = 1

    return (accommodation_type.base_price * units * quantity).quantize(Decimal("0.01"))


def _allocated_quantity(resource, start_date, end_date, now, exclude_reservation_id=None):
    allocations = ReservationAllocation.objects.filter(
        resource=resource,
        reservation__start_date__lt=end_date,
        reservation__end_date__gt=start_date,
    ).filter(
        Q(reservation__status=Reservation.Status.CONFIRMED)
        | Q(
            reservation__status=Reservation.Status.HELD,
            reservation__expires_at__gt=now,
        )
    )
    if exclude_reservation_id is not None:
        allocations = allocations.exclude(reservation_id=exclude_reservation_id)
    return allocations.aggregate(total=Sum("quantity"))["total"] or 0


@transaction.atomic
def create_temporary_hold(
    *,
    customer,
    resource_id,
    start_date,
    end_date,
    quantity=1,
    hold_minutes=15,
    customer_note="",
):
    """Atomically reserve inventory for a short period while a customer decides."""
    if not getattr(customer, "is_authenticated", False):
        raise ValidationError("An authenticated customer is required.")
    if hold_minutes < 1 or hold_minutes > 60:
        raise ValidationError("A hold must last between 1 and 60 minutes.")

    resource = (
        BookableResource.objects.select_for_update()
        .select_related("accommodation_type__listing")
        .get(pk=resource_id)
    )
    accommodation_type = resource.accommodation_type
    listing = accommodation_type.listing

    if not resource.is_active or not accommodation_type.is_active:
        raise ValidationError("This accommodation resource is not available.")
    if listing.status != "published":
        raise ValidationError("Only published listings can be reserved.")
    if listing.offer_type == "sale":
        raise ValidationError("A property listed for sale cannot be reserved.")
    if not listing.has_current_authority():
        raise ValidationError("The listing's ownership or management authority is no longer current.")
    if not listing.costs_disclosed or listing.availability_freshness() != "fresh":
        raise ValidationError("The listing's availability confirmation or cost disclosure is no longer current.")
    if listing.expires_at and listing.expires_at <= timezone.now():
        raise ValidationError("This listing has expired.")
    if resource.inventory_mode == BookableResource.InventoryMode.EXCLUSIVE and quantity != 1:
        raise ValidationError("An exclusive resource can only be held once.")
    if quantity < 1 or quantity > resource.capacity:
        raise ValidationError("Requested quantity exceeds the resource capacity.")

    if ReservationBlock.objects.filter(
        listing=listing,
        start_date__lt=end_date,
        end_date__gt=start_date,
    ).filter(Q(resource__isnull=True) | Q(resource=resource)).exists():
        raise ValidationError("The provider has blocked these dates for this accommodation.")

    quoted_total = calculate_reservation_quote(
        accommodation_type, start_date, end_date, quantity
    )
    now = timezone.now()
    allocated = _allocated_quantity(resource, start_date, end_date, now)
    if allocated + quantity > resource.capacity:
        raise ValidationError("The selected accommodation is no longer available for those dates.")

    reservation = Reservation.objects.create(
        listing=listing,
        customer=customer,
        start_date=start_date,
        end_date=end_date,
        status=Reservation.Status.HELD,
        expires_at=now + timedelta(minutes=hold_minutes),
        quoted_total=quoted_total,
        currency=accommodation_type.currency,
        pricing_unit=accommodation_type.pricing_unit,
        customer_note=customer_note,
    )
    ReservationAllocation.objects.create(
        reservation=reservation,
        resource=resource,
        quantity=quantity,
    )
    status_event = ReservationStatusEvent.objects.create(
        reservation=reservation,
        event_type=ReservationStatusEvent.EventType.CREATED,
        from_status="",
        to_status=Reservation.Status.HELD,
        actor=customer,
        note="Temporary inventory hold created.",
    )
    _notify_status_event(
        reservation, status_event, _current_listing_contact(listing),
        "reservation_created",
    )
    return reservation


@transaction.atomic
def confirm_reservation(*, reservation_id, actor=None):
    """Confirm an unexpired hold after rechecking inventory under a row lock."""
    reservation = (
        Reservation.objects.select_for_update()
        .select_related("listing")
        .get(pk=reservation_id)
    )
    if reservation.status != Reservation.Status.HELD:
        raise ValidationError("Only an active temporary hold can be confirmed.")
    now = timezone.now()
    if not reservation.expires_at or reservation.expires_at <= now:
        # Do not persist a status change and then raise inside this atomic block:
        # the exception would roll the update back. The expiry cleanup handles it.
        raise ValidationError("This temporary hold has expired.")
    if reservation.listing.status != "published":
        raise ValidationError("The listing is no longer published.")
    if (
        not reservation.listing.has_current_authority()
        or not reservation.listing.costs_disclosed
        or reservation.listing.availability_freshness() != "fresh"
        or (reservation.listing.expires_at and reservation.listing.expires_at <= now)
    ):
        raise ValidationError("The listing is no longer eligible for reservation confirmation.")

    allocations = list(
        reservation.allocations.select_related("resource").order_by("resource_id")
    )
    for allocation in allocations:
        resource = BookableResource.objects.select_for_update().get(pk=allocation.resource_id)
        allocated = _allocated_quantity(
            resource,
            reservation.start_date,
            reservation.end_date,
            now,
            exclude_reservation_id=reservation.pk,
        )
        if allocated + allocation.quantity > resource.capacity:
            raise ValidationError("The resource is no longer available for those dates.")

    reservation.status = Reservation.Status.CONFIRMED
    reservation.expires_at = None
    reservation.save(update_fields=["status", "expires_at", "updated_at"])
    status_event = ReservationStatusEvent.objects.create(
        reservation=reservation,
        event_type=ReservationStatusEvent.EventType.CONFIRMED,
        from_status=Reservation.Status.HELD,
        to_status=Reservation.Status.CONFIRMED,
        actor=actor or reservation.customer,
    )
    _notify_status_event(
        reservation, status_event, _current_listing_contact(reservation.listing),
        "reservation_confirmed",
    )
    return reservation


@transaction.atomic
def cancel_reservation(*, reservation_id, actor):
    """Allow the customer, listing lister, or staff to cancel a reservation."""
    reservation = Reservation.objects.select_for_update().select_related(
        "listing", "customer"
    ).get(pk=reservation_id)
    is_customer = actor.pk == reservation.customer_id
    is_listing_manager = can_manage_listing(actor, reservation.listing)
    if not (is_customer or is_listing_manager):
        raise ValidationError("You are not allowed to cancel this reservation.")
    if reservation.status not in BLOCKING_STATUSES:
        raise ValidationError("Only held or confirmed reservations can be cancelled.")
    previous_status = reservation.status
    reservation.status = Reservation.Status.CANCELLED
    reservation.expires_at = None
    reservation.save(update_fields=["status", "expires_at", "updated_at"])
    status_event = ReservationStatusEvent.objects.create(
        reservation=reservation,
        event_type=ReservationStatusEvent.EventType.CANCELLED,
        from_status=previous_status,
        to_status=Reservation.Status.CANCELLED,
        actor=actor,
    )
    recipient = (
        _current_listing_contact(reservation.listing)
        if is_customer else reservation.customer
    )
    _notify_status_event(reservation, status_event, recipient, "reservation_cancelled")
    return reservation


@transaction.atomic
def reject_reservation(*, reservation_id, actor, note=""):
    """Allow the current listing manager to reject an unconfirmed hold."""
    reservation = Reservation.objects.select_for_update().select_related(
        "listing", "customer"
    ).get(pk=reservation_id)
    if not can_manage_listing(actor, reservation.listing):
        raise ValidationError("You are not authorised to manage this listing.")
    if reservation.status != Reservation.Status.HELD:
        raise ValidationError("Only an active temporary hold can be rejected.")
    reservation.status = Reservation.Status.REJECTED
    reservation.expires_at = None
    reservation.save(update_fields=["status", "expires_at", "updated_at"])
    status_event = ReservationStatusEvent.objects.create(
        reservation=reservation,
        event_type=ReservationStatusEvent.EventType.REJECTED,
        from_status=Reservation.Status.HELD,
        to_status=Reservation.Status.REJECTED,
        actor=actor,
        note=note,
    )
    _notify_status_event(
        reservation, status_event, reservation.customer, "reservation_rejected"
    )
    return reservation


def complete_past_reservations(as_of_date=None):
    """Complete confirmed stays whose checkout date has arrived.

    Each reservation is locked and transitioned with its immutable history
    event and recipient-scoped notifications in one transaction.
    """
    as_of_date = as_of_date or timezone.localdate()
    reservation_ids = list(
        Reservation.objects.filter(
            status=Reservation.Status.CONFIRMED,
            end_date__lte=as_of_date,
        ).values_list("pk", flat=True)
    )
    completed = 0
    for reservation_id in reservation_ids:
        with transaction.atomic():
            reservation = (
                Reservation.objects.select_for_update()
                .select_related("customer", "listing__authorization", "listing__lister")
                .filter(
                    pk=reservation_id,
                    status=Reservation.Status.CONFIRMED,
                    end_date__lte=as_of_date,
                )
                .first()
            )
            if reservation is None:
                continue
            reservation.status = Reservation.Status.COMPLETED
            reservation.save(update_fields=["status", "updated_at"])
            status_event = ReservationStatusEvent.objects.create(
                reservation=reservation,
                event_type=ReservationStatusEvent.EventType.COMPLETED,
                from_status=Reservation.Status.CONFIRMED,
                to_status=Reservation.Status.COMPLETED,
                actor=None,
                note="The reservation stay period has ended.",
            )
            _notify_status_event(
                reservation,
                status_event,
                reservation.customer,
                "reservation_completed",
            )
            _notify_status_event(
                reservation,
                status_event,
                _current_listing_contact(reservation.listing),
                "reservation_completed",
            )
            completed += 1
    return completed


def expire_reservation_holds(now=None):
    """Mark elapsed holds expired and record each transition atomically."""
    now = now or timezone.now()
    expired = 0
    ids = list(
        Reservation.objects.filter(
            status=Reservation.Status.HELD,
            expires_at__lte=now,
        ).values_list("pk", flat=True)
    )
    for reservation_id in ids:
        with transaction.atomic():
            reservation = Reservation.objects.select_for_update().filter(
                pk=reservation_id,
                status=Reservation.Status.HELD,
                expires_at__lte=now,
            ).first()
            if reservation is None:
                continue
            reservation.status = Reservation.Status.EXPIRED
            reservation.expires_at = None
            reservation.save(update_fields=["status", "expires_at", "updated_at"])
            status_event = ReservationStatusEvent.objects.create(
                reservation=reservation,
                event_type=ReservationStatusEvent.EventType.EXPIRED,
                from_status=Reservation.Status.HELD,
                to_status=Reservation.Status.EXPIRED,
                actor=None,
                note="Temporary hold expired automatically.",
            )
            _notify_status_event(
                reservation, status_event, reservation.customer, "reservation_expired"
            )
            expired += 1
    return expired
