from rest_framework.test import APIRequestFactory, force_authenticate
from django.core.exceptions import ValidationError
from rest_framework import status

from .messaging_models import ReservationMessage
from .messaging_views import ReservationMessagesView
from .test_inventory import InventoryModelFixture


class ReservationMessagingAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        self.factory = APIRequestFactory()
        from accounts.models import Profile
        self.other_user = Profile.objects.create_user(username="messaging_other", password="A-strong-password-948!", bio="Other")
        self.reservation = self.make_reservation()
        self.reservation.save()

    def test_customer_can_send_and_read_their_conversation(self):
        request = self.factory.post(
            f"/api/booking/reservations/{self.reservation.pk}/messages/",
            {"body": "Hello, what time is check-in?"},
            format="json",
        )
        force_authenticate(request, user=self.customer)
        sent = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(sent.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sent.data["sender_id"], self.customer.pk)

        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/"
        )
        force_authenticate(request, user=self.customer)
        received = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(received.status_code, status.HTTP_200_OK)
        self.assertEqual(len(received.data), 1)
        self.assertEqual(received.data[0]["body"], "Hello, what time is check-in?")

    def test_authorised_listing_provider_can_reply(self):
        message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Could you confirm the arrival instructions?",
        )
        request = self.factory.post(
            f"/api/booking/reservations/{self.reservation.pk}/messages/",
            {"body": "Check-in begins at 2 PM."},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["sender_id"], self.lister.pk)
        self.assertEqual(self.reservation.messages.count(), 2)

    def test_unrelated_account_cannot_read_or_send_messages(self):
        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/"
        )
        force_authenticate(request, user=self.other_user)
        response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        request = self.factory.post(
            f"/api/booking/reservations/{self.reservation.pk}/messages/",
            {"body": "Not authorised"},
            format="json",
        )
        force_authenticate(request, user=self.other_user)
        response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.reservation.messages.count(), 0)

    def test_blank_or_oversized_messages_are_rejected(self):
        for body in ("   ", "x" * 4001):
            request = self.factory.post(
                f"/api/booking/reservations/{self.reservation.pk}/messages/",
                {"body": body},
                format="json",
            )
            force_authenticate(request, user=self.customer)
            response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.reservation.messages.count(), 0)

    def test_messages_are_append_only(self):
        message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Original message",
        )
        message.body = "Edited message"
        with self.assertRaises(ValidationError):
            message.save()
        with self.assertRaises(ValidationError):
            message.delete()
