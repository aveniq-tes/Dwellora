from unittest.mock import patch

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.test import APIRequestFactory, force_authenticate

from .messaging_models import (
    ReservationConversationState,
    ReservationMessage,
    ReservationNotification,
)
from .messaging_views import ReservationMessagesView
from .notification_views import (
    ReservationNotificationInboxView,
    ReservationNotificationReadView,
)
from .test_inventory import InventoryModelFixture
from .services import cancel_reservation, confirm_reservation, expire_reservation_holds, reject_reservation
from .inventory_models import Reservation


class ReservationNotificationAPITests(InventoryModelFixture):
    def setUp(self):
        super().setUp()
        self.factory = APIRequestFactory()
        from accounts.models import Profile
        self.other_user = Profile.objects.create_user(
            username="notification_other",
            password="A-strong-password-948!",
            bio="Other",
        )
        self.reservation = self.make_reservation()
        self.reservation.save()

    def send_message(self, sender, body="A reservation message"):
        request = self.factory.post(
            f"/api/booking/reservations/{self.reservation.pk}/messages/",
            {"body": body},
            format="json",
        )
        force_authenticate(request, user=sender)
        return ReservationMessagesView.as_view()(request, pk=self.reservation.pk)

    def inbox(self, user, query=""):
        request = self.factory.get(f"/api/booking/notifications/{query}")
        force_authenticate(request, user=user)
        return ReservationNotificationInboxView.as_view()(request)

    def test_customer_message_notifies_current_listing_provider_only(self):
        response = self.send_message(self.customer, "Can I check in early?")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.lister.pk)
        self.assertEqual(notification.reservation_id, self.reservation.pk)
        self.assertEqual(notification.message_id, response.data["id"])
        self.assertNotEqual(notification.recipient_id, self.customer.pk)

    def test_provider_reply_notifies_customer_not_sender(self):
        response = self.send_message(self.lister, "Check-in begins at 2 PM.")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.customer.pk)
        self.assertEqual(notification.message_id, response.data["id"])
        self.assertFalse(
            ReservationNotification.objects.filter(recipient=self.lister).exists()
        )

    def test_inbox_is_recipient_scoped_and_does_not_expose_other_users_events(self):
        self.send_message(self.customer)
        customer_inbox = self.inbox(self.customer)
        provider_inbox = self.inbox(self.lister)
        unrelated_inbox = self.inbox(self.other_user)
        self.assertEqual(customer_inbox.data["results"], [])
        self.assertEqual(len(provider_inbox.data["results"]), 1)
        self.assertEqual(provider_inbox.data["unread_count"], 1)
        self.assertEqual(unrelated_inbox.data["results"], [])

    def test_only_recipient_can_mark_notification_read(self):
        self.send_message(self.customer)
        notification = ReservationNotification.objects.get()
        request = self.factory.post(
            f"/api/booking/notifications/{notification.pk}/read/",
            {},
            format="json",
        )
        force_authenticate(request, user=self.customer)
        denied = ReservationNotificationReadView.as_view()(request, pk=notification.pk)
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)

        request = self.factory.post(
            f"/api/booking/notifications/{notification.pk}/read/",
            {},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        marked = ReservationNotificationReadView.as_view()(request, pk=notification.pk)
        self.assertEqual(marked.status_code, status.HTTP_200_OK)
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)
        self.assertEqual(self.inbox(self.lister).data["unread_count"], 0)

    def test_notification_read_state_is_independent_from_conversation_cursor(self):
        self.send_message(self.customer)
        notification = ReservationNotification.objects.get()
        request = self.factory.post(
            f"/api/booking/notifications/{notification.pk}/read/",
            {},
            format="json",
        )
        force_authenticate(request, user=self.lister)
        response = ReservationNotificationReadView.as_view()(request, pk=notification.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            ReservationConversationState.objects.filter(
                reservation=self.reservation,
                user=self.lister,
            ).exists()
        )

    def test_notification_creation_failure_rolls_back_message(self):
        with patch(
            "booking.messaging_views.ReservationNotification.objects.get_or_create",
            side_effect=RuntimeError("notification storage unavailable"),
        ):
            with self.assertRaises(RuntimeError):
                self.send_message(self.customer)
        self.assertEqual(self.reservation.messages.count(), 0)
        self.assertEqual(ReservationNotification.objects.count(), 0)

    def test_duplicate_notification_for_same_recipient_message_event_is_rejected(self):
        message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="One event",
        )
        ReservationNotification.objects.create(
            recipient=self.lister,
            reservation=self.reservation,
            message=message,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            ReservationNotification.objects.bulk_create([
                ReservationNotification(
                    recipient=self.lister,
                    reservation=self.reservation,
                    message=message,
                )
            ])

    def test_inbox_paginates_and_validates_cursor(self):
        self.send_message(self.customer, "First")
        # Add another event with a distinct message while retaining the same
        # recipient and reservation to exercise stable descending cursors.
        second_message = ReservationMessage.objects.create(
            reservation=self.reservation,
            sender=self.customer,
            body="Second",
        )
        ReservationNotification.objects.create(
            recipient=self.lister,
            reservation=self.reservation,
            message=second_message,
        )
        page = self.inbox(self.lister, "?limit=1")
        self.assertEqual(len(page.data["results"]), 1)
        self.assertTrue(page.data["has_more"])
        older = self.inbox(self.lister, f"?before={page.data['next_before']}&limit=1")
        self.assertEqual(len(older.data["results"]), 1)
        self.assertFalse(older.data["has_more"])
        invalid = self.inbox(self.lister, "?before=not-a-number")
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)


    def make_held_reservation(self, *, expires_at=None):
        from datetime import timedelta
        from django.utils import timezone
        reservation = self.make_reservation(
            status=Reservation.Status.HELD,
            expires_at=expires_at or timezone.now() + timedelta(minutes=10),
        )
        reservation.save()
        return reservation

    def test_rejection_notifies_guest(self):
        reservation = self.make_held_reservation()
        reject_reservation(reservation_id=reservation.pk, actor=self.lister, note="Unavailable")
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.customer.pk)
        self.assertIsNone(notification.message_id)
        self.assertEqual(notification.status_event.event_type, "rejected")
        inbox = self.inbox(self.customer)
        self.assertEqual(inbox.data["results"][0]["title"], "Reservation request declined")
        self.assertEqual(inbox.data["results"][0]["message_preview"], "Unavailable")

    def test_guest_cancellation_notifies_current_provider(self):
        reservation = self.make_reservation(status=Reservation.Status.CONFIRMED)
        reservation.save()
        cancel_reservation(reservation_id=reservation.pk, actor=self.customer)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.lister.pk)
        self.assertEqual(notification.event_type, "reservation_cancelled")

    def test_provider_cancellation_notifies_guest(self):
        reservation = self.make_reservation(status=Reservation.Status.CONFIRMED)
        reservation.save()
        cancel_reservation(reservation_id=reservation.pk, actor=self.lister)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.customer.pk)

    def test_expired_hold_notifies_guest(self):
        from datetime import timedelta
        from django.utils import timezone
        reservation = self.make_held_reservation(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(expire_reservation_holds(), 1)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.customer.pk)
        self.assertEqual(notification.event_type, "reservation_expired")

    def test_confirmation_notifies_current_provider(self):
        from property.listing_models import Listing
        reservation = self.make_held_reservation()
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PUBLISHED)
        confirm_reservation(reservation_id=reservation.pk, actor=self.customer)
        notification = ReservationNotification.objects.get()
        self.assertEqual(notification.recipient_id, self.lister.pk)
        self.assertEqual(notification.event_type, "reservation_confirmed")


    def test_completed_stay_notifies_guest_and_current_listing_contact(self):
        from .services import complete_past_reservations
        from datetime import date

        reservation = self.make_reservation(
            status=Reservation.Status.CONFIRMED,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
        )
        reservation.save()
        self.assertEqual(
            complete_past_reservations(as_of_date=date(2027, 2, 12)),
            1,
        )
        notifications = ReservationNotification.objects.filter(
            status_event__reservation=reservation,
            event_type="reservation_completed",
        )
        self.assertSetEqual(
            set(notifications.values_list("recipient_id", flat=True)),
            {self.customer.pk, self.lister.pk},
        )
        guest_inbox = self.inbox(self.customer)
        self.assertEqual(guest_inbox.data["results"][0]["title"], "Reservation stay completed")
