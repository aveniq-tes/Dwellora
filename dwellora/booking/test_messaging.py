from rest_framework.test import APIRequestFactory, force_authenticate
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.db.models.deletion import ProtectedError
from rest_framework import status
from rest_framework.throttling import ScopedRateThrottle

from .messaging_models import ReservationMessage, ReservationConversationState
from .messaging_views import ReservationMessagesView, ReservationConversationReadView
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


class ReservationConversationReadReceiptTests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        self.factory = APIRequestFactory()
        from accounts.models import Profile
        self.other_user = Profile.objects.create_user(
            username="read_receipt_other",
            password="A-strong-password-948!",
            bio="Other",
        )
        self.reservation = self.make_reservation()
        self.reservation.save()

    def mark_read(self, user, message_id=None):
        if message_id is None:
            message_id = (
                ReservationMessage.objects.filter(reservation=self.reservation)
                .order_by("-pk")
                .values_list("pk", flat=True)
                .first()
            )
        payload = {"last_read_message_id": message_id} if message_id else {}
        request = self.factory.post(
            f"/api/booking/reservations/{self.reservation.pk}/messages/read/",
            payload,
            format="json",
        )
        force_authenticate(request, user=user)
        return ReservationConversationReadView.as_view()(
            request,
            pk=self.reservation.pk,
        )

    def message_page(self, user):
        request = self.factory.get(
            f"/api/booking/reservations/{self.reservation.pk}/messages/"
        )
        force_authenticate(request, user=user)
        return ReservationMessagesView.as_view()(request, pk=self.reservation.pk)

    def test_unread_count_is_incoming_only_and_read_cursor_is_per_participant(self):
        guest_message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Guest question",
        )
        provider_message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="Provider reply",
        )

        guest_page = self.message_page(self.customer)
        provider_page = self.message_page(self.lister)
        self.assertEqual(guest_page.data["unread_count"], 1)
        self.assertEqual(provider_page.data["unread_count"], 1)

        guest_receipt = self.mark_read(self.customer)
        self.assertEqual(guest_receipt.status_code, status.HTTP_200_OK)
        self.assertEqual(guest_receipt.data["read_through_message_id"], provider_message.pk)
        self.assertEqual(guest_receipt.data["unread_count"], 0)

        # The provider can see that the guest has read through the provider reply.
        provider_page = self.message_page(self.lister)
        self.assertEqual(provider_page.data["unread_count"], 1)
        self.assertEqual(
            provider_page.data["counterparty_read_through_message_id"],
            provider_message.pk,
        )
        provider_receipt = self.mark_read(self.lister)
        self.assertEqual(provider_receipt.data["read_through_message_id"], provider_message.pk)
        self.assertEqual(provider_receipt.data["unread_count"], 0)

        guest_page_after_provider_read = self.message_page(self.customer)
        self.assertEqual(
            guest_page_after_provider_read.data["counterparty_read_through_message_id"],
            provider_message.pk,
        )

        guest_state = ReservationConversationState.objects.get(
            reservation=self.reservation,
            user=self.customer,
        )
        provider_state = ReservationConversationState.objects.get(
            reservation=self.reservation,
            user=self.lister,
        )
        self.assertEqual(guest_state.last_read_message_id, provider_message.pk)
        self.assertEqual(provider_state.last_read_message_id, provider_message.pk)
        self.assertGreater(provider_message.pk, guest_message.pk)

    def test_read_receipt_is_idempotent_and_does_not_mark_later_messages_read(self):
        first = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="First reply",
        )
        self.assertEqual(self.mark_read(self.customer).data["read_through_message_id"], first.pk)

        later = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="A later reply",
        )
        repeated = self.mark_read(self.customer)
        self.assertEqual(repeated.data["read_through_message_id"], later.pk)
        self.assertEqual(repeated.data["unread_count"], 0)

        # A new incoming message after the cursor becomes unread again.
        newest = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="One more update",
        )
        page = self.message_page(self.customer)
        self.assertEqual(page.data["unread_count"], 1)
        self.assertGreater(newest.pk, repeated.data["read_through_message_id"])

    def test_unrelated_user_cannot_mark_conversation_read(self):
        ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="Private provider reply",
        )
        response = self.mark_read(self.other_user)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(
            ReservationConversationState.objects.filter(
                reservation=self.reservation,
                user=self.other_user,
            ).exists()
        )

    def test_empty_conversation_can_be_marked_read_safely(self):
        response = self.mark_read(self.customer)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["read_through_message_id"])
        self.assertEqual(response.data["unread_count"], 0)

    def test_messages_arriving_after_the_visible_page_remain_unread(self):
        visible_message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="Visible reply",
        )
        page = self.message_page(self.customer)
        self.assertEqual(page.data["unread_count"], 1)

        arrived_after_fetch = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.lister,
            body="Arrived while the page was loading",
        )
        response = self.mark_read(
            self.customer,
            message_id=page.data["results"][-1]["id"],
        )

        self.assertEqual(response.data["read_through_message_id"], visible_message.pk)
        self.assertEqual(response.data["unread_count"], 1)
        self.assertGreater(arrived_after_fetch.pk, response.data["read_through_message_id"])

    def test_read_cursor_rejects_message_from_another_reservation(self):
        other_reservation = self.make_reservation()
        other_reservation.save()
        foreign_message = ReservationMessage.objects.create(
            reservation=other_reservation,
            sender=self.lister,
            body="Not part of this conversation",
        )
        response = self.mark_read(
            self.customer,
            message_id=foreign_message.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            ReservationConversationState.objects.filter(
                reservation=self.reservation,
                user=self.customer,
            ).exists()
        )


class ReservationMessageThrottleConfigurationTests(TestCase):
    def test_messages_are_throttled_on_post_but_not_read_polling(self):
        from django.test import RequestFactory
        from django.conf import settings
        view = ReservationMessagesView()
        view.request = RequestFactory().get("/messages/")
        self.assertEqual(view.get_throttles(), [])
        view.request = RequestFactory().post("/messages/")
        throttles = view.get_throttles()
        self.assertEqual(len(throttles), 1)
        self.assertIsInstance(throttles[0], ScopedRateThrottle)
        self.assertEqual(view.throttle_scope, "reservation_message")
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["reservation_message"], "30/hour")
