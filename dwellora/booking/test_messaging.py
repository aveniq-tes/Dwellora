from rest_framework.test import APIRequestFactory, force_authenticate
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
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
        self.assertEqual(len(received.data["results"]), 1)
        self.assertEqual(received.data["results"][0]["body"], "Hello, what time is check-in?")

    def test_authorised_listing_provider_can_reply(self):
        ReservationMessage.objects.create(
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

    def test_message_history_returns_latest_page_and_older_cursor(self):
        for index in range(65):
            ReservationMessage.objects.create(
                reservation=self.reservation,
                sender=self.customer,
                body=f"Message {index + 1}",
            )

        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/"
        )
        force_authenticate(request, user=self.customer)
        latest = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)

        self.assertEqual(latest.status_code, status.HTTP_200_OK)
        self.assertEqual(len(latest.data["results"]), 50)
        self.assertTrue(latest.data["has_more"])
        self.assertEqual(latest.data["results"][0]["body"], "Message 16")
        self.assertEqual(latest.data["results"][-1]["body"], "Message 65")

        cursor = latest.data["next_before"]
        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/?before={cursor}"
        )
        force_authenticate(request, user=self.customer)
        older = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)

        self.assertEqual(len(older.data["results"]), 15)
        self.assertFalse(older.data["has_more"])
        self.assertEqual(older.data["results"][0]["body"], "Message 1")
        self.assertEqual(older.data["results"][-1]["body"], "Message 15")
        self.assertLess(older.data["results"][-1]["id"], latest.data["results"][0]["id"])

    def test_message_page_size_is_bounded_and_cursor_is_validated(self):
        for index in range(3):
            ReservationMessage.objects.create(
                reservation=self.reservation,
                sender=self.customer,
                body=f"Message {index + 1}",
            )

        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/?limit=10000"
        )
        force_authenticate(request, user=self.customer)
        response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(len(response.data["results"]), 3)

        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/?before=invalid"
        )
        force_authenticate(request, user=self.customer)
        response = ReservationMessagesView.as_view()(request, pk=self.reservation.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_bulk_queryset_mutations_are_blocked(self):
        message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Keep this message",
        )
        with self.assertRaises(ValidationError):
            ReservationMessage.objects.filter(pk=message.pk).update(body="Changed")
        with self.assertRaises(ValidationError):
            ReservationMessage.objects.filter(pk=message.pk).delete()
        message.refresh_from_db()
        self.assertEqual(message.body, "Keep this message")

    def test_reservation_cannot_be_deleted_while_message_history_exists(self):
        ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Retain this conversation",
        )
        with self.assertRaises(ProtectedError):
            self.reservation.delete()
        self.assertTrue(ReservationMessage.objects.filter(reservation=self.reservation).exists())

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
