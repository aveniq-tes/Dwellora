from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class AccommodationType(models.Model):
    """A sellable category of accommodation attached to one marketplace listing."""

    class PricingUnit(models.TextChoices):
        NIGHT = "night", "Per night"
        MONTH = "month", "Per month"
        ACADEMIC_TERM = "academic_term", "Per academic term"
        TOTAL = "total", "Fixed total"

    listing = models.ForeignKey(
        "property.Listing",
        on_delete=models.CASCADE,
        related_name="accommodation_types",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(max_length=2000, blank=True)
    pricing_unit = models.CharField(
        max_length=20,
        choices=PricingUnit.choices,
        default=PricingUnit.NIGHT,
    )
    base_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, default="GHS")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "booking_accommodation_type"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "name"],
                name="unique_listing_accommodation_type",
            ),
            models.CheckConstraint(
                condition=Q(base_price__gte=0),
                name="accommodation_type_price_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.listing_id and self.listing.offer_type == "sale":
            raise ValidationError({
                "listing": "Accommodation inventory can only belong to rental or short-stay listings."
            })

    def __str__(self):
        return f"{self.listing.headline} · {self.name}"


class BookableResource(models.Model):
    """A physical room/apartment/bed, or a capacity-controlled shared space."""

    class ResourceKind(models.TextChoices):
        ROOM = "room", "Room"
        APARTMENT = "apartment", "Apartment"
        BED = "bed", "Bed"
        SPACE = "space", "Shared space"

    class InventoryMode(models.TextChoices):
        EXCLUSIVE = "exclusive", "One reservation at a time"
        CAPACITY = "capacity", "Shared capacity"

    accommodation_type = models.ForeignKey(
        AccommodationType,
        on_delete=models.CASCADE,
        related_name="resources",
    )
    code = models.CharField(max_length=80)
    name = models.CharField(max_length=120, blank=True)
    resource_kind = models.CharField(
        max_length=20,
        choices=ResourceKind.choices,
        default=ResourceKind.ROOM,
    )
    inventory_mode = models.CharField(
        max_length=20,
        choices=InventoryMode.choices,
        default=InventoryMode.EXCLUSIVE,
    )
    capacity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Maximum simultaneous occupants or allocations for this resource.",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "booking_bookable_resource"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["accommodation_type", "code"],
                name="unique_accommodation_resource_code",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gte=1),
                name="bookable_resource_capacity_positive",
            ),
            models.CheckConstraint(
                condition=~Q(inventory_mode="exclusive") | Q(capacity=1),
                name="exclusive_resource_capacity_one",
            ),
        ]

    def clean(self):
        super().clean()
        if self.inventory_mode == self.InventoryMode.EXCLUSIVE and self.capacity != 1:
            raise ValidationError({
                "capacity": "Exclusive resources must have capacity equal to one."
            })

    def __str__(self):
        return f"{self.accommodation_type.name} · {self.code}"


class Reservation(models.Model):
    """A customer's dated request or booking; prices are snapshotted at creation."""

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        HELD = "held", "Temporarily held"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"
        COMPLETED = "completed", "Completed"

    listing = models.ForeignKey(
        "property.Listing",
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="accommodation_reservations",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.REQUESTED,
    )
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Required for temporary holds; expired holds no longer block inventory.",
    )
    quoted_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, default="GHS")
    pricing_unit = models.CharField(max_length=20, choices=AccommodationType.PricingUnit.choices)
    customer_note = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "booking_reservation"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["customer", "status", "created_at"], name="reservation_customer_idx"),
            models.Index(fields=["listing", "status", "start_date", "end_date"], name="reservation_listing_dates_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="reservation_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(quoted_total__gte=0),
                name="reservation_quote_nonnegative",
            ),
            models.CheckConstraint(
                condition=~Q(status="held") | Q(expires_at__isnull=False),
                name="held_reservation_requires_expiry",
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must be after start date."})
        if self.listing_id and self.listing.offer_type == "sale":
            raise ValidationError({"listing": "A sale listing cannot receive accommodation reservations."})
        if self.status == self.Status.HELD and not self.expires_at:
            raise ValidationError({"expires_at": "A temporary hold must have an expiry time."})

    def __str__(self):
        return f"Reservation #{self.pk or 'new'} · {self.start_date} to {self.end_date}"


class ReservationAllocation(models.Model):
    """The quantity of a resource consumed by one reservation."""

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    resource = models.ForeignKey(
        BookableResource,
        on_delete=models.PROTECT,
        related_name="allocations",
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "booking_reservation_allocation"
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "resource"],
                name="unique_reservation_resource_allocation",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="reservation_allocation_quantity_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.reservation_id and self.resource_id:
            if self.reservation.listing_id != self.resource.accommodation_type.listing_id:
                raise ValidationError({
                    "resource": "The resource must belong to the reservation's listing."
                })
            if self.quantity > self.resource.capacity:
                raise ValidationError({
                    "quantity": "Allocation cannot exceed the resource's total capacity."
                })
            if (
                self.resource.inventory_mode == BookableResource.InventoryMode.EXCLUSIVE
                and self.quantity != 1
            ):
                raise ValidationError({
                    "quantity": "Exclusive resources can only be allocated once."
                })

    def __str__(self):
        return f"{self.resource} × {self.quantity}"


class ReservationStatusEvent(models.Model):
    """Append-only record of who changed a reservation and why."""

    class EventType(models.TextChoices):
        CREATED = "created", "Hold created"
        CONFIRMED = "confirmed", "Reservation confirmed"
        CANCELLED = "cancelled", "Reservation cancelled"
        REJECTED = "rejected", "Reservation rejected"
        EXPIRED = "expired", "Hold expired"
        COMPLETED = "completed", "Stay completed"

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.PROTECT,
        related_name="status_events",
    )
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    from_status = models.CharField(max_length=20, choices=Reservation.Status.choices, blank=True)
    to_status = models.CharField(max_length=20, choices=Reservation.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservation_status_events",
    )
    note = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "booking_reservation_status_event"
        ordering = ["created_at", "pk"]
        indexes = [
            models.Index(fields=["reservation", "created_at"], name="reservation_event_time_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Reservation status history is append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Reservation status history cannot be deleted.")

    def __str__(self):
        return f"Reservation #{self.reservation_id}: {self.from_status or 'new'} → {self.to_status}"


class ReservationBlock(models.Model):
    """Provider-defined unavailable dates for a listing or a specific resource."""
    listing = models.ForeignKey(
        "property.Listing",
        on_delete=models.CASCADE,
        related_name="reservation_blocks",
    )
    resource = models.ForeignKey(
        BookableResource,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reservation_blocks",
        help_text="Leave empty to block the entire listing's inventory.",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=250, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_reservation_blocks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "booking_reservation_block"
        ordering = ["start_date", "created_at"]
        indexes = [models.Index(fields=["listing", "start_date", "end_date"], name="reservation_block_dates_idx")]
        constraints = [models.CheckConstraint(condition=Q(end_date__gt=F("start_date")), name="reservation_block_end_after_start")]

    def clean(self):
        super().clean()
        if self.end_date and self.start_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "Block end date must be after start date."})
        if self.resource_id and self.listing_id and self.resource.accommodation_type.listing_id != self.listing_id:
            raise ValidationError({"resource": "Blocked resource must belong to the selected listing."})

    def __str__(self):
        scope = self.resource.code if self.resource_id else "Entire listing"
        return f"{scope}: {self.start_date} to {self.end_date}"
