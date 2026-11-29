from datetime import date

from rest_framework.test import APIRequestFactory, force_authenticate
from django.test import TestCase

from accounts.models import Profile
from .inventory_models import Reservation
from .inventory_views import (
    ManagedListingReservationListView,
    MyReservationDetailView,
    MyReservationListView,
    PublicListingInventoryView,
    ReservationCancelView,
    ReservationConfirmView,
    ReservationHoldCreateView,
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
