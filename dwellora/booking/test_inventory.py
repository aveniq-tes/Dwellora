from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import Profile
from property.models import Property
from property.listing_models import (
    Listing,
    ListingAvailabilityConfirmation,
    PropertyOwnership,
)
from .inventory_models import (
    AccommodationType,
    BookableResource,
    Reservation,
    ReservationAllocation,
    ReservationStatusEvent,
)


class InventoryModelFixture(TestCase):
    def setUp(self):
        self.customer = Profile.objects.create_user(
            username="inventory_customer",
            password="A-strong-password-948!",
            bio="Customer",
        )
        self.lister = Profile.objects.create_user(
            username="inventory_lister",
            password="A-strong-password-948!",
            bio="Lister",
        )
        property_record = Property.objects.create(
            title="Accra City Hotel",
            property_type="Hotel",
            region="Greater Accra",
            city="Accra",
        )
        self.listing = Listing.objects.create(
            property=property_record,
            lister=self.lister,
            offer_type=Listing.OfferType.SHORT_STAY,
            headline="Accra City Hotel - Standard Room",
            price=Decimal("450.00"),
            billing_period="night",
            costs_disclosed=True,
        )
        self.staff = Profile.objects.create_user(
            username="inventory_staff",
            password="A-strong-password-948!",
            bio="Staff",
            is_staff=True,
        )
        PropertyOwnership.objects.create(
            property=property_record,
            claimant=self.lister,
            status=PropertyOwnership.Status.VERIFIED,
            reviewed_by=self.staff,
            reviewed_at=timezone.now(),
        )
        ListingAvailabilityConfirmation.objects.create(
            listing=self.listing,
            confirmed_by=self.lister,
            is_available=True,
        )
        self.accommodation_type = AccommodationType.objects.create(
            listing=self.listing,
            name="Standard room",
            pricing_unit=AccommodationType.PricingUnit.NIGHT,
            base_price=Decimal("450.00"),
        )
        self.resource = BookableResource.objects.create(
            accommodation_type=self.accommodation_type,
            code="ROOM-101",
            resource_kind=BookableResource.ResourceKind.ROOM,
        )

    def make_reservation(self, **overrides):
        values = {
            "listing": self.listing,
            "customer": self.customer,
            "start_date": date(2027, 2, 10),
            "end_date": date(2027, 2, 12),
            "quoted_total": Decimal("900.00"),
            "currency": "GHS",
            "pricing_unit": AccommodationType.PricingUnit.NIGHT,
        }
        values.update(overrides)
        return Reservation(**values)


class AccommodationTypeTests(InventoryModelFixture):
    def test_same_type_name_cannot_be_repeated_on_one_listing(self):
        duplicate = AccommodationType(
            listing=self.listing,
            name="Standard room",
            base_price=Decimal("450.00"),
        )
        with self.assertRaises(ValidationError):
            duplicate.full_clean()

    def test_sale_listing_cannot_have_accommodation_inventory(self):
        sale_listing = Listing.objects.create(
            property=self.listing.property,
            lister=self.lister,
            offer_type=Listing.OfferType.SALE,
            headline="Hotel building for sale",
            price=Decimal("1000000.00"),
            costs_disclosed=True,
        )
        category = AccommodationType(
            listing=sale_listing,
            name="Suite",
            base_price=Decimal("800.00"),
        )
        with self.assertRaises(ValidationError):
            category.full_clean()


class BookableResourceTests(InventoryModelFixture):
    def test_exclusive_resource_must_have_capacity_one(self):
        resource = BookableResource(
            accommodation_type=self.accommodation_type,
            code="ROOM-102",
            inventory_mode=BookableResource.InventoryMode.EXCLUSIVE,
            capacity=2,
        )
        with self.assertRaises(ValidationError):
            resource.full_clean()

    def test_shared_resource_can_have_multiple_capacity(self):
        resource = BookableResource.objects.create(
            accommodation_type=self.accommodation_type,
            code="DORM-A",
            resource_kind=BookableResource.ResourceKind.SPACE,
            inventory_mode=BookableResource.InventoryMode.CAPACITY,
            capacity=8,
        )
        self.assertEqual(resource.capacity, 8)


class ReservationModelTests(InventoryModelFixture):
    def test_end_date_must_be_after_start_date(self):
        reservation = self.make_reservation(
            start_date=date(2027, 2, 12),
            end_date=date(2027, 2, 12),
        )
        with self.assertRaises(ValidationError):
            reservation.full_clean()

    def test_temporary_hold_requires_expiry(self):
        reservation = self.make_reservation(status=Reservation.Status.HELD)
        with self.assertRaises(ValidationError):
            reservation.full_clean()

    def test_temporary_hold_accepts_expiry(self):
        from django.utils import timezone

        reservation = self.make_reservation(
            status=Reservation.Status.HELD,
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        reservation.full_clean()

    def test_allocation_must_match_reservation_listing(self):
        other_property = Property.objects.create(
            title="Kumasi Apartments",
            property_type="Apartment",
            region="Ashanti",
            city="Kumasi",
        )
        other_listing = Listing.objects.create(
            property=other_property,
            lister=self.lister,
            offer_type=Listing.OfferType.RENT,
            headline="Kumasi apartment",
            price=Decimal("2000.00"),
            billing_period="month",
            costs_disclosed=True,
        )
        other_type = AccommodationType.objects.create(
            listing=other_listing,
            name="One bedroom",
            pricing_unit=AccommodationType.PricingUnit.MONTH,
            base_price=Decimal("2000.00"),
        )
        other_resource = BookableResource.objects.create(
            accommodation_type=other_type,
            code="APT-1",
            resource_kind=BookableResource.ResourceKind.APARTMENT,
        )
        reservation = self.make_reservation()
        reservation.save()
        allocation = ReservationAllocation(
            reservation=reservation,
            resource=other_resource,
            quantity=1,
        )
        with self.assertRaises(ValidationError):
            allocation.full_clean()

    def test_allocation_cannot_exceed_resource_capacity(self):
        reservation = self.make_reservation()
        reservation.save()
        allocation = ReservationAllocation(
            reservation=reservation,
            resource=self.resource,
            quantity=2,
        )
        with self.assertRaises(ValidationError):
            allocation.full_clean()

class ReservationServiceTests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        # The service only accepts publicly bookable listings. Publication gates
        # are covered by the existing listing test suite.
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)

    def test_nightly_quote_is_calculated_on_the_server(self):
        from .services import calculate_reservation_quote

        self.assertEqual(
            calculate_reservation_quote(
                self.accommodation_type,
                date(2027, 2, 10),
                date(2027, 2, 12),
                2,
            ),
            Decimal("1800.00"),
        )

    def test_monthly_quote_requires_complete_calendar_months(self):
        from .services import calculate_reservation_quote

        self.accommodation_type.pricing_unit = AccommodationType.PricingUnit.MONTH
        self.accommodation_type.base_price = Decimal("2000.00")
        self.assertEqual(
            calculate_reservation_quote(
                self.accommodation_type,
                date(2027, 1, 31),
                date(2027, 3, 31),
            ),
            Decimal("4000.00"),
        )
        with self.assertRaises(ValidationError):
            calculate_reservation_quote(
                self.accommodation_type,
                date(2027, 1, 10),
                date(2027, 2, 9),
            )

    def test_overlapping_exclusive_resource_holds_are_rejected(self):
        from .services import create_temporary_hold

        create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        with self.assertRaises(ValidationError):
            create_temporary_hold(
                customer=self.customer,
                resource_id=self.resource.pk,
                start_date=date(2027, 2, 11),
                end_date=date(2027, 2, 13),
            )

    def test_adjacent_stays_do_not_overlap(self):
        from .services import create_temporary_hold

        create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        next_hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 12),
            end_date=date(2027, 2, 14),
        )
        self.assertEqual(next_hold.status, Reservation.Status.HELD)

    def test_shared_capacity_is_accounted_for_across_overlapping_holds(self):
        from .services import create_temporary_hold

        self.resource.inventory_mode = BookableResource.InventoryMode.CAPACITY
        self.resource.capacity = 4
        self.resource.save()
        create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
            quantity=3,
        )
        with self.assertRaises(ValidationError):
            create_temporary_hold(
                customer=self.customer,
                resource_id=self.resource.pk,
                start_date=date(2027, 2, 11),
                end_date=date(2027, 2, 13),
                quantity=2,
            )

    def test_expired_hold_does_not_block_inventory(self):
        from django.utils import timezone
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        Reservation.objects.filter(pk=hold.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        replacement = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        self.assertNotEqual(hold.pk, replacement.pk)

    def test_cancellation_releases_inventory(self):
        from .services import cancel_reservation, create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        cancel_reservation(reservation_id=hold.pk, actor=self.customer)
        replacement = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        self.assertEqual(replacement.status, Reservation.Status.HELD)

    def test_confirmation_converts_hold_without_double_counting_itself(self):
        from .services import confirm_reservation, create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        confirmed = confirm_reservation(reservation_id=hold.pk)
        self.assertEqual(confirmed.status, Reservation.Status.CONFIRMED)
        self.assertIsNone(confirmed.expires_at)

    def test_hold_is_rejected_when_listing_ownership_authority_is_revoked(self):
        from .services import create_temporary_hold

        PropertyOwnership.objects.filter(
            property=self.listing.property,
            claimant=self.lister,
        ).update(status=PropertyOwnership.Status.REVOKED)

        with self.assertRaises(ValidationError):
            create_temporary_hold(
                customer=self.customer,
                resource_id=self.resource.pk,
                start_date=date(2027, 2, 10),
                end_date=date(2027, 2, 12),
            )

    def test_hold_is_rejected_when_listing_availability_confirmation_is_stale(self):
        from django.utils import timezone
        from .services import create_temporary_hold

        Listing.objects.filter(pk=self.listing.pk).update(
            availability_confirmed_at=timezone.now() - timedelta(days=31)
        )

        with self.assertRaises(ValidationError):
            create_temporary_hold(
                customer=self.customer,
                resource_id=self.resource.pk,
                start_date=date(2027, 2, 10),
                end_date=date(2027, 2, 12),
            )


class ReservationStatusHistoryTests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)

    def test_temporary_hold_records_creation_event(self):
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        event = hold.status_events.get()
        self.assertEqual(event.event_type, ReservationStatusEvent.EventType.CREATED)
        self.assertEqual(event.to_status, Reservation.Status.HELD)
        self.assertEqual(event.actor_id, self.customer.pk)

    def test_automatic_hold_expiry_is_recorded_in_history(self):
        from django.utils import timezone
        from .services import create_temporary_hold, expire_reservation_holds

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        Reservation.objects.filter(pk=hold.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(expire_reservation_holds(), 1)
        self.assertEqual(
            list(hold.status_events.values_list("to_status", flat=True)),
            [Reservation.Status.HELD, Reservation.Status.EXPIRED],
        )

    def test_status_history_cannot_be_edited_or_deleted(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        event = hold.status_events.get()
        event.note = "Changed after the fact"
        with self.assertRaises(DjangoValidationError):
            event.save()
        with self.assertRaises(DjangoValidationError):
            event.delete()


class ReservationHoldExpiryCommandTests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)

    def test_dry_run_reports_elapsed_holds_without_mutating(self):
        from io import StringIO
        from django.core.management import call_command
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        Reservation.objects.filter(pk=hold.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        output = StringIO()
        call_command("expire_reservation_holds", dry_run=True, stdout=output)
        hold.refresh_from_db()
        self.assertEqual(hold.status, Reservation.Status.HELD)
        self.assertIn("1 elapsed hold", output.getvalue())

    def test_command_expires_holds_and_records_history(self):
        from io import StringIO
        from django.core.management import call_command
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        Reservation.objects.filter(pk=hold.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        output = StringIO()
        call_command("expire_reservation_holds", stdout=output)
        hold.refresh_from_db()
        self.assertEqual(hold.status, Reservation.Status.EXPIRED)
        self.assertEqual(hold.status_events.count(), 2)
        self.assertIn("Expired 1", output.getvalue())



class ReservationCompletionLifecycleTests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)

    def test_past_confirmed_stay_is_completed_and_history_is_appended(self):
        from .services import complete_past_reservations

        reservation = self.make_reservation(
            status=Reservation.Status.CONFIRMED,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        reservation.save()
        self.assertEqual(complete_past_reservations(as_of_date=date(2027, 2, 12)), 1)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.COMPLETED)
        event = reservation.status_events.get(event_type=ReservationStatusEvent.EventType.COMPLETED)
        self.assertEqual(event.from_status, Reservation.Status.CONFIRMED)
        self.assertEqual(event.to_status, Reservation.Status.COMPLETED)
        self.assertIsNone(event.actor_id)

    def test_future_confirmed_stay_is_not_completed(self):
        from .services import complete_past_reservations

        reservation = self.make_reservation(
            status=Reservation.Status.CONFIRMED,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        reservation.save()
        self.assertEqual(complete_past_reservations(as_of_date=date(2027, 2, 11)), 0)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)
        self.assertFalse(reservation.status_events.filter(event_type=ReservationStatusEvent.EventType.COMPLETED).exists())

    def test_completion_is_idempotent_and_does_not_complete_holds(self):
        from .services import complete_past_reservations

        confirmed = self.make_reservation(
            status=Reservation.Status.CONFIRMED,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        confirmed.save()
        held = self.make_reservation(
            status=Reservation.Status.HELD,
            expires_at=timezone.now() + timedelta(minutes=10),
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        held.save()
        self.assertEqual(complete_past_reservations(as_of_date=date(2027, 2, 12)), 1)
        self.assertEqual(complete_past_reservations(as_of_date=date(2027, 2, 12)), 0)
        held.refresh_from_db()
        self.assertEqual(held.status, Reservation.Status.HELD)
        self.assertEqual(confirmed.status_events.filter(event_type=ReservationStatusEvent.EventType.COMPLETED).count(), 1)


    def test_completion_command_dry_run_and_execution(self):
        from io import StringIO
        from django.core.management import call_command

        reservation = self.make_reservation(
            status=Reservation.Status.CONFIRMED,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        reservation.save()
        dry_output = StringIO()
        call_command(
            "complete_past_reservations",
            as_of="2027-02-12",
            dry_run=True,
            stdout=dry_output,
        )
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)
        self.assertIn("1 confirmed reservation", dry_output.getvalue())

        output = StringIO()
        call_command("complete_past_reservations", as_of="2027-02-12", stdout=output)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.COMPLETED)
        self.assertIn("Completed 1 reservation", output.getvalue())
