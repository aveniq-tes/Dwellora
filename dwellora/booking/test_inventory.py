from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import Profile
from property.models import Property
from property.listing_models import Listing
from .inventory_models import (
    AccommodationType,
    BookableResource,
    Reservation,
    ReservationAllocation,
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
