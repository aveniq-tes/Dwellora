from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle

from .inventory_models import Reservation
from .messaging_models import ReservationMessage, ReservationConversationState, ReservationNotification
from .messaging_serializers import ReservationMessageSerializer
from .services import can_manage_listing


class ReservationParticipantView(APIView):
    """Shared participant-only reservation lookup for messaging endpoints."""

    permission_classes = [permissions.IsAuthenticated]

    def get_reservation(self, pk, user):
        reservation = get_object_or_404(
            Reservation.objects.select_related("listing", "listing__authorization", "customer"),
            pk=pk,
        )
        if (
            reservation.customer_id != user.pk
            and not can_manage_listing(user, reservation.listing)
        ):
            raise NotFound("Reservation not found.")
        return reservation

    @staticmethod
    def unread_count(reservation, user, state=None):
        messages = ReservationMessage.objects.filter(reservation=reservation).exclude(
            sender_id=user.pk
        )
        if state and state.last_read_message_id:
            messages = messages.filter(pk__gt=state.last_read_message_id)
        return messages.count()


class ReservationMessagesView(ReservationParticipantView):
    """Private, paginated conversation for its customer and authorised provider."""

    throttle_scope = "reservation_message"

    def get_throttles(self):
        # Read polling and pagination remain unrestricted; only sending is throttled.
        if self.request.method != "POST":
            return []
        return [ScopedRateThrottle()]

    DEFAULT_PAGE_SIZE = 50
    MAX_PAGE_SIZE = 100

    def get(self, request, pk):
        reservation = self.get_reservation(pk, request.user)

        raw_limit = request.query_params.get("limit", self.DEFAULT_PAGE_SIZE)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            raise ValidationError({"limit": "Enter a valid page size."})
        if limit < 1:
            raise ValidationError({"limit": "Page size must be at least 1."})
        limit = min(limit, self.MAX_PAGE_SIZE)

        raw_before = request.query_params.get("before")
        messages_query = ReservationMessage.objects.filter(reservation=reservation)
        if raw_before is not None:
            try:
                before_id = int(raw_before)
            except (TypeError, ValueError):
                raise ValidationError({"before": "Enter a valid message cursor."})
            if before_id < 1:
                raise ValidationError({"before": "Enter a valid message cursor."})
            messages_query = messages_query.filter(pk__lt=before_id)

        page = list(
            messages_query.select_related("sender").order_by("-pk")[: limit + 1]
        )
        has_more = len(page) > limit
        page = list(reversed(page[:limit]))
        state = ReservationConversationState.objects.filter(
            reservation=reservation,
            user=request.user,
        ).first()
        # The other side is the customer for a provider, or any authorised
        # provider participant for the customer. Only expose the cursor, not
        # the other participant's account identity.
        counterparty_state = (
            ReservationConversationState.objects.filter(reservation=reservation)
            .exclude(user=request.user)
            .exclude(last_read_message__isnull=True)
            .order_by("-last_read_message_id")
            .first()
        )
        return Response({
            "results": ReservationMessageSerializer(page, many=True).data,
            "has_more": has_more,
            "next_before": page[0].pk if has_more and page else None,
            "unread_count": self.unread_count(reservation, request.user, state),
            "read_through_message_id": state.last_read_message_id if state else None,
            "counterparty_read_through_message_id": (
                counterparty_state.last_read_message_id if counterparty_state else None
            ),
        })

    @transaction.atomic
    def post(self, request, pk):
        reservation = self.get_reservation(pk, request.user)
        body = request.data.get("body", "")
        if not isinstance(body, str):
            raise ValidationError({"body": "Enter a text message."})
        body = body.strip()
        if not body:
            raise ValidationError({"body": "A message cannot be empty."})
        if len(body) > 4000:
            raise ValidationError({"body": "Messages cannot exceed 4,000 characters."})
        message = ReservationMessage.objects.create(
            reservation=reservation,
            sender=request.user,
            body=body,
        )

        # Notify only the other real reservation participant. Staff access is
        # administrative and does not make staff a conversation participant.
        recipient = None
        listing = reservation.listing
        authorization = getattr(listing, "authorization", None)
        if request.user.pk == reservation.customer_id:
            if listing.has_current_authority():
                recipient = (
                    authorization.lister
                    if authorization is not None
                    else listing.lister
                )
        elif (
            authorization is not None
            and authorization.lister_id == request.user.pk
            and authorization.is_current()
        ) or (
            authorization is None
            and listing.lister_id == request.user.pk
            and listing.has_current_authority()
        ):
            recipient = reservation.customer

        if recipient is not None and recipient.pk != request.user.pk:
            ReservationNotification.objects.get_or_create(
                recipient=recipient,
                reservation=reservation,
                message=message,
                event_type=ReservationNotification.EventType.MESSAGE_RECEIVED,
            )

        return Response(
            ReservationMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )


class ReservationConversationReadView(ReservationParticipantView):
    """Advance only the authenticated participant's read cursor."""

    @transaction.atomic
    def post(self, request, pk):
        reservation = self.get_reservation(pk, request.user)
        raw_message_id = request.data.get("last_read_message_id")
        read_message = None
        if raw_message_id is not None:
            try:
                message_id = int(raw_message_id)
            except (TypeError, ValueError):
                raise ValidationError({
                    "last_read_message_id": "Enter a valid message ID."
                })
            if message_id < 1:
                raise ValidationError({
                    "last_read_message_id": "Enter a valid message ID."
                })
            read_message = ReservationMessage.objects.filter(
                reservation=reservation,
                pk=message_id,
            ).first()
            if read_message is None:
                raise ValidationError({
                    "last_read_message_id": "The message does not belong to this conversation."
                })

        state, _ = ReservationConversationState.objects.get_or_create(
            reservation=reservation,
            user=request.user,
        )
        state = ReservationConversationState.objects.select_for_update().get(pk=state.pk)

        if (
            read_message
            and (
                state.last_read_message_id is None
                or read_message.pk > state.last_read_message_id
            )
        ):
            state.last_read_message = read_message
            state.last_read_at = timezone.now()
            state.save(update_fields=["last_read_message", "last_read_at", "updated_at"])

        return Response({
            "reservation_id": reservation.pk,
            "read_through_message_id": state.last_read_message_id,
            "last_read_at": state.last_read_at,
            "unread_count": self.unread_count(reservation, request.user, state),
        })
