from datetime import date

from rest_framework.test import APIRequestFactory, force_authenticate
from django.test import TestCase
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import Profile
from .inventory_models import AccommodationType, BookableResource, Reservation, ReservationBlock
from .inventory_views import (
    ManagedListingReservationListView,
    ManagedAccommodationTypeListCreateView,
    ManagedResourceListCreateView,
    ManagedResourceDetailView,
    ReservationRejectView,
    ReservationStatusHistoryView,
    MyReservationDetailView,
    MyReservationListView,
    PublicListingInventoryView,
    PublicListingAvailabilityView,
    ReservationCancelView,
    ReservationConfirmView,
    ReservationHoldCreateView,
    ManagedReservationBlockListCreateView,
    ManagedReservationBlockDetailView,
)
from .test_inventory import InventoryModelFixture


class ReservationAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        from property.listing_models import Listing

        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)
        self.other_customer = Profile.objects.create_user(
            username="other_reservation_customer",
            password="A-strong-password-948!",
            bio="Other customer",
        )
        self.factory = APIRequestFactory()

    def test_authenticated_customer_can_create_a_server_priced_hold(self):
        request = self.factory.post("/api/booking/reservations/holds/", {
            "resource_id": self.resource.pk,
            "start_date": "2027-02-10",
            "end_date": "2027-02-12",
            "quantity": 1,
            "customer_note": "Late arrival",
        }, format="json")
        force_authenticate(request, user=self.customer)

        response = ReservationHoldCreateView.as_view()(request)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["quoted_total"], "900.00")
        self.assertEqual(response.data["status"], Reservation.Status.HELD)
        self.assertEqual(response.data["customer_id"], self.customer.pk)

    def test_customer_cannot_request_an_invalid_date_range(self):
        request = self.factory.post("/api/booking/reservations/holds/", {
            "resource_id": self.resource.pk,
            "start_date": "2027-02-12",
            "end_date": "2027-02-10",
        }, format="json")
        force_authenticate(request, user=self.customer)

        response = ReservationHoldCreateView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("end_date", response.data)

    def test_customer_reservation_list_is_scoped_to_the_authenticated_user(self):
        own_reservation = self.make_reservation()
        own_reservation.save()
        other_reservation = self.make_reservation(customer=self.other_customer)
        other_reservation.save()

        request = self.factory.get("/api/booking/reservations/mine/")
        force_authenticate(request, user=self.customer)
        response = MyReservationListView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [own_reservation.pk])
        self.assertNotIn(other_reservation.pk, [item["id"] for item in response.data])

    def test_customer_cannot_retrieve_another_customers_reservation(self):
        reservation = self.make_reservation(customer=self.other_customer)
        reservation.save()
        request = self.factory.get(f"/api/booking/reservations/mine/{reservation.pk}/")
        force_authenticate(request, user=self.customer)

        response = MyReservationDetailView.as_view()(request, pk=reservation.pk)

        self.assertEqual(response.status_code, 404)

    def test_customer_can_confirm_only_their_own_hold(self):
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        request = self.factory.post(f"/api/booking/reservations/{hold.pk}/confirm/")
        force_authenticate(request, user=self.other_customer)

        denied = ReservationConfirmView.as_view()(request, pk=hold.pk)
        self.assertEqual(denied.status_code, 404)

        request = self.factory.post(f"/api/booking/reservations/{hold.pk}/confirm/")
        force_authenticate(request, user=self.customer)
        confirmed = ReservationConfirmView.as_view()(request, pk=hold.pk)
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.data["status"], Reservation.Status.CONFIRMED)

    def test_listing_lister_can_view_reservations_but_unrelated_user_cannot(self):
        reservation = self.make_reservation()
        reservation.save()

        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/reservations/"
        )
        force_authenticate(request, user=self.lister)
        allowed = ManagedListingReservationListView.as_view()(
            request, listing_pk=self.listing.pk
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual([item["id"] for item in allowed.data], [reservation.pk])

        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/reservations/"
        )
        force_authenticate(request, user=self.other_customer)
        denied = ManagedListingReservationListView.as_view()(
            request, listing_pk=self.listing.pk
        )
        self.assertEqual(denied.status_code, 403)

    def test_listing_manager_can_cancel_and_release_a_customer_hold(self):
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        request = self.factory.post(f"/api/booking/reservations/{hold.pk}/cancel/")
        force_authenticate(request, user=self.lister)

        response = ReservationCancelView.as_view()(request, pk=hold.pk)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Reservation.Status.CANCELLED)

    def test_public_inventory_is_visible_only_for_published_rental_listings(self):
        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/inventory/"
        )
        response = PublicListingInventoryView.as_view()(
            request, listing_pk=self.listing.pk
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["name"], "Standard room")
        self.assertEqual(response.data[0]["resources"][0]["code"], "ROOM-101")


class InventoryManagementAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        from property.listing_models import Listing

        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)
        self.other_user = Profile.objects.create_user(
            username="inventory_unrelated_user",
            password="A-strong-password-948!",
            bio="Unrelated",
        )
        self.factory = APIRequestFactory()

    def test_listing_lister_can_create_accommodation_type(self):
        request = self.factory.post(
            f"/api/booking/listings/{self.listing.pk}/inventory/manage/",
            {
                "name": "Deluxe suite",
                "description": "Large room with ensuite",
                "pricing_unit": "night",
                "base_price": "700.00",
                "currency": "GHS",
                "is_active": True,
            },
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ManagedAccommodationTypeListCreateView.as_view()(
            request, listing_pk=self.listing.pk
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            AccommodationType.objects.filter(listing=self.listing, name="Deluxe suite").exists()
        )

    def test_lister_loses_inventory_management_when_ownership_is_revoked(self):
        from property.listing_models import PropertyOwnership

        PropertyOwnership.objects.filter(
            property=self.listing.property,
            claimant=self.lister,
        ).update(status=PropertyOwnership.Status.REVOKED)
        request = self.factory.post(
            f"/api/booking/listings/{self.listing.pk}/inventory/manage/",
            {"name": "Should not be created", "base_price": "1.00"},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ManagedAccommodationTypeListCreateView.as_view()(
            request, listing_pk=self.listing.pk
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            AccommodationType.objects.filter(
                listing=self.listing, name="Should not be created"
            ).exists()
        )

    def test_unrelated_user_cannot_create_accommodation_inventory(self):
        request = self.factory.post(
            f"/api/booking/listings/{self.listing.pk}/inventory/manage/",
            {"name": "Unauthorised", "base_price": "1.00"},
            format="json",
        )
        force_authenticate(request, user=self.other_user)
        response = ManagedAccommodationTypeListCreateView.as_view()(
            request, listing_pk=self.listing.pk
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            AccommodationType.objects.filter(listing=self.listing, name="Unauthorised").exists()
        )

    def test_manager_can_add_a_resource_to_their_accommodation_type(self):
        request = self.factory.post(
            f"/api/booking/listings/{self.listing.pk}/inventory/types/{self.accommodation_type.pk}/resources/",
            {
                "code": "ROOM-102",
                "name": "Second standard room",
                "resource_kind": "room",
                "inventory_mode": "exclusive",
                "capacity": 1,
                "is_active": True,
            },
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ManagedResourceListCreateView.as_view()(
            request,
            listing_pk=self.listing.pk,
            type_pk=self.accommodation_type.pk,
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            BookableResource.objects.filter(
                accommodation_type=self.accommodation_type,
                code="ROOM-102",
            ).exists()
        )

    def test_manager_cannot_reduce_capacity_below_existing_overlapping_holds(self):
        from .services import create_temporary_hold

        shared = BookableResource.objects.create(
            accommodation_type=self.accommodation_type,
            code="DORM-SHARED",
            resource_kind=BookableResource.ResourceKind.SPACE,
            inventory_mode=BookableResource.InventoryMode.CAPACITY,
            capacity=5,
        )
        create_temporary_hold(
            customer=self.customer,
            resource_id=shared.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
            quantity=3,
        )
        request = self.factory.patch(
            f"/api/booking/listings/{self.listing.pk}/inventory/resources/{shared.pk}/",
            {"capacity": 2},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ManagedResourceDetailView.as_view()(
            request, listing_pk=self.listing.pk, resource_pk=shared.pk
        )
        self.assertEqual(response.status_code, 400)
        shared.refresh_from_db()
        self.assertEqual(shared.capacity, 5)

    def test_manager_can_reject_a_temporary_hold_and_history_is_recorded(self):
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        request = self.factory.post(
            f"/api/booking/reservations/{hold.pk}/reject/",
            {"note": "Dates are no longer available."},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ReservationRejectView.as_view()(request, pk=hold.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Reservation.Status.REJECTED)
        self.assertEqual(hold.status_events.count(), 2)

    def test_customer_can_read_own_reservation_history_but_other_users_cannot(self):
        from .services import create_temporary_hold

        hold = create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        request = self.factory.get(f"/api/booking/reservations/{hold.pk}/history/")
        force_authenticate(request, user=self.customer)
        allowed = ReservationStatusHistoryView.as_view()(request, pk=hold.pk)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(len(allowed.data), 1)
        self.assertEqual(allowed.data[0]["to_status"], Reservation.Status.HELD)

        request = self.factory.get(f"/api/booking/reservations/{hold.pk}/history/")
        force_authenticate(request, user=self.other_user)
        denied = ReservationStatusHistoryView.as_view()(request, pk=hold.pk)
        self.assertEqual(denied.status_code, 403)


class PublicAvailabilityAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        from property.listing_models import Listing
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)
        self.factory = APIRequestFactory()

    def test_public_availability_returns_quote_and_available_capacity(self):
        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/availability/",
            {"start_date": "2027-02-10", "end_date": "2027-02-12", "quantity": 1},
        )
        response = PublicListingAvailabilityView.as_view()(request, listing_pk=self.listing.pk)
        self.assertEqual(response.status_code, 200)
        item = response.data["accommodation_types"][0]["resources"][0]
        self.assertTrue(item["available"])
        self.assertEqual(item["available_quantity"], 1)
        self.assertEqual(item["quoted_total"], "900.00")

    def test_active_hold_reduces_public_available_capacity(self):
        from .services import create_temporary_hold
        create_temporary_hold(
            customer=self.customer,
            resource_id=self.resource.pk,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/availability/",
            {"start_date": "2027-02-10", "end_date": "2027-02-12"},
        )
        response = PublicListingAvailabilityView.as_view()(request, listing_pk=self.listing.pk)
        item = response.data["accommodation_types"][0]["resources"][0]
        self.assertFalse(item["available"])
        self.assertEqual(item["available_quantity"], 0)
        self.assertIsNone(item["quoted_total"])

    def test_invalid_dates_return_validation_error(self):
        request = self.factory.get(
            f"/api/booking/listings/{self.listing.pk}/availability/",
            {"start_date": "2027-02-12", "end_date": "2027-02-10"},
        )
        response = PublicListingAvailabilityView.as_view()(request, listing_pk=self.listing.pk)
        self.assertEqual(response.status_code, 400)


class ProviderCalendarBlockAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        from property.listing_models import Listing
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)
        self.factory = APIRequestFactory()

    def test_manager_can_block_dates_and_public_availability_reflects_it(self):
        request = self.factory.post(
            f"/api/booking/listings/{self.listing.pk}/calendar/blocks/",
            {"start_date":"2027-02-10","end_date":"2027-02-12","reason":"Maintenance"},
            format="json",
        )
        force_authenticate(request,user=self.lister)
        created=ManagedReservationBlockListCreateView.as_view()(request,listing_pk=self.listing.pk)
        self.assertEqual(created.status_code,201)
        request=self.factory.get(f"/api/booking/listings/{self.listing.pk}/availability/?start_date=2027-02-10&end_date=2027-02-12")
        available=PublicListingAvailabilityView.as_view()(request,listing_pk=self.listing.pk)
        item=available.data["accommodation_types"][0]["resources"][0]
        self.assertFalse(item["available"])
        self.assertEqual(item["available_quantity"],0)

    def test_customer_hold_is_rejected_for_blocked_dates(self):
        ReservationBlock.objects.create(listing=self.listing,start_date=date(2027,2,10),end_date=date(2027,2,12),reason="Repairs",created_by=self.lister)
        request=self.factory.post("/api/booking/reservations/holds/",{"resource_id":self.resource.pk,"start_date":"2027-02-10","end_date":"2027-02-12"},format="json")
        force_authenticate(request,user=self.customer)
        response=ReservationHoldCreateView.as_view()(request)
        self.assertEqual(response.status_code,400)
        self.assertIn("blocked",str(response.data).lower())

    def test_provider_cannot_block_dates_with_active_reservation(self):
        reservation=self.make_reservation(status=Reservation.Status.CONFIRMED)
        reservation.save()
        from .inventory_models import ReservationAllocation
        ReservationAllocation.objects.create(reservation=reservation,resource=self.resource,quantity=1)
        request=self.factory.post(f"/api/booking/listings/{self.listing.pk}/calendar/blocks/",{"start_date":"2027-02-10","end_date":"2027-02-12"},format="json")
        force_authenticate(request,user=self.lister)
        response=ManagedReservationBlockListCreateView.as_view()(request,listing_pk=self.listing.pk)
        self.assertEqual(response.status_code,409)

    def test_unrelated_account_cannot_view_or_create_calendar_blocks(self):
        outsider=Profile.objects.create_user(username="calendar_outsider",password="A-strong-password-948!",bio="No access")
        request=self.factory.post(f"/api/booking/listings/{self.listing.pk}/calendar/blocks/",{"start_date":"2027-02-10","end_date":"2027-02-12"},format="json")
        force_authenticate(request,user=outsider)
        response=ManagedReservationBlockListCreateView.as_view()(request,listing_pk=self.listing.pk)
        self.assertEqual(response.status_code,403)

    def test_manager_can_remove_block_and_reopen_dates(self):
        block=ReservationBlock.objects.create(listing=self.listing,start_date=date(2027,2,10),end_date=date(2027,2,12),created_by=self.lister)
        request=self.factory.delete(f"/api/booking/listings/{self.listing.pk}/calendar/blocks/{block.pk}/")
        force_authenticate(request,user=self.lister)
        response=ManagedReservationBlockDetailView.as_view()(request,listing_pk=self.listing.pk,block_pk=block.pk)
        self.assertEqual(response.status_code,204)
        self.assertFalse(ReservationBlock.objects.filter(pk=block.pk).exists())


class ReservationHoldThrottleConfigurationTests(TestCase):
    def test_hold_creation_has_scoped_throttle(self):
        self.assertEqual(ReservationHoldCreateView.throttle_scope, "reservation_hold")
        self.assertIn(ScopedRateThrottle, ReservationHoldCreateView.throttle_classes)

    def test_reservation_hold_rate_is_configured(self):
        from django.conf import settings
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["reservation_hold"], "10/hour")
