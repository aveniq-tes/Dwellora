"""Real-database concurrency coverage for reservation inventory locks.

These tests run against PostgreSQL in CI. SQLite does not implement row-level
SELECT FOR UPDATE locking and therefore cannot validate this race.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

from django.db import close_old_connections, connection
from django.test import TransactionTestCase
from django.utils import timezone

from accounts.models import Profile
from property.models import Property
from property.listing_models import Listing, ListingAvailabilityConfirmation, PropertyOwnership
from .inventory_models import AccommodationType, BookableResource, Reservation
from .services import create_temporary_hold


class ConcurrentReservationHoldTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.customer_a = Profile.objects.create_user(
            username="race_customer_a", password="Strong-password-1!", bio="Customer A"
        )
        self.customer_b = Profile.objects.create_user(
            username="race_customer_b", password="Strong-password-1!", bio="Customer B"
        )
        self.lister = Profile.objects.create_user(
            username="race_lister", password="Strong-password-1!", bio="Lister"
        )
        self.staff = Profile.objects.create_user(
            username="race_staff", password="Strong-password-1!", bio="Staff", is_staff=True
        )
        property_record = Property.objects.create(
            title="Concurrency Test Property",
            property_type="Hotel",
            region="Greater Accra",
            city="Accra",
        )
        PropertyOwnership.objects.create(
            property=property_record,
            claimant=self.lister,
            status=PropertyOwnership.Status.VERIFIED,
            reviewed_by=self.staff,
            reviewed_at=timezone.now(),
        )
        self.listing = Listing.objects.create(
            property=property_record,
            lister=self.lister,
            offer_type=Listing.OfferType.SHORT_STAY,
            headline="Concurrency test room",
            price="400.00",
            billing_period="night",
            costs_disclosed=True,
            status=Listing.Status.PUBLISHED,
        )
        ListingAvailabilityConfirmation.objects.create(
            listing=self.listing,
            confirmed_by=self.lister,
            is_available=True,
        )
        category = AccommodationType.objects.create(
            listing=self.listing,
            name="Single room",
            pricing_unit=AccommodationType.PricingUnit.NIGHT,
            base_price="400.00",
        )
        self.resource = BookableResource.objects.create(
            accommodation_type=category,
            code="RACE-1",
            resource_kind=BookableResource.ResourceKind.ROOM,
            capacity=1,
        )

    def concurrent_attempt(self, customer, barrier):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            try:
                hold = create_temporary_hold(
                    customer=customer,
                    resource_id=self.resource.pk,
                    start_date=date(2027, 5, 10),
                    end_date=date(2027, 5, 12),
                    quantity=1,
                )
                return ("held", hold.pk)
            except Exception as exc:
                # Return the validation result from the losing transaction;
                # unexpected exceptions are re-raised and fail the test.
                from django.core.exceptions import ValidationError
                if isinstance(exc, ValidationError):
                    return ("rejected", str(exc))
                raise
        finally:
            close_old_connections()

    def test_simultaneous_holds_cannot_oversell_single_capacity(self):
        if connection.vendor != "postgresql":
            self.skipTest("This race test requires PostgreSQL row-level locking.")

        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda customer: self.concurrent_attempt(customer, barrier),
                (self.customer_a, self.customer_b),
            ))

        successful_holds = [result for result in results if result[0] == "held"]
        self.assertEqual(len(successful_holds), 1, results)
        self.assertEqual(
            Reservation.objects.filter(
                allocations__resource=self.resource,
                status=Reservation.Status.HELD,
            ).count(),
            1,
        )


    def test_capacity_reduction_and_hold_creation_are_serialized(self):
        if connection.vendor != "postgresql":
            self.skipTest("This race test requires PostgreSQL row-level locking.")

        self.resource.inventory_mode = BookableResource.InventoryMode.CAPACITY
        self.resource.resource_kind = BookableResource.ResourceKind.SPACE
        self.resource.capacity = 2
        self.resource.save()
        barrier = Barrier(2)

        def hold_two_spaces():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    hold = create_temporary_hold(
                        customer=self.customer_a,
                        resource_id=self.resource.pk,
                        start_date=date(2027, 5, 10),
                        end_date=date(2027, 5, 12),
                        quantity=2,
                    )
                    return ("hold_created", hold.pk)
                except Exception as exc:
                    from django.core.exceptions import ValidationError
                    if isinstance(exc, ValidationError):
                        return ("hold_rejected", str(exc))
                    raise
            finally:
                close_old_connections()

        def reduce_capacity():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                from rest_framework.test import APIRequestFactory, force_authenticate
                from .inventory_views import ManagedResourceDetailView

                request = APIRequestFactory().patch(
                    f"/api/booking/listings/{self.listing.pk}/inventory/resources/{self.resource.pk}/",
                    {"capacity": 1},
                    format="json",
                )
                force_authenticate(request, user=self.lister)
                response = ManagedResourceDetailView.as_view()(
                    request,
                    listing_pk=self.listing.pk,
                    resource_pk=self.resource.pk,
                )
                return ("capacity_updated" if response.status_code == 200 else "capacity_rejected", response.status_code)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            hold_future = pool.submit(hold_two_spaces)
            capacity_future = pool.submit(reduce_capacity)
            outcomes = [hold_future.result(), capacity_future.result()]

        successful_operations = sum(
            outcome[0] in ("hold_created", "capacity_updated")
            for outcome in outcomes
        )
        self.assertEqual(successful_operations, 1, outcomes)
        self.resource.refresh_from_db()
        allocations = Reservation.objects.filter(
            allocations__resource=self.resource,
            status=Reservation.Status.HELD,
        )
        if outcomes[0][0] == "hold_created":
            self.assertEqual(self.resource.capacity, 2)
            self.assertEqual(allocations.first().allocations.get(resource=self.resource).quantity, 2)
        else:
            self.assertEqual(self.resource.capacity, 1)
            self.assertFalse(allocations.exists())
