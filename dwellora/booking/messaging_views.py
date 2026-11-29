from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .inventory_models import Reservation
from .messaging_models import ReservationMessage
from .messaging_serializers import ReservationMessageSerializer
from .services import can_manage_listing


class ReservationMessagesView(APIView):
    """Private reservation conversation for its customer and authorised provider."""

    permission_classes = [permissions.IsAuthenticated]
    DEFAULT_PAGE_SIZE = 50
    MAX_PAGE_SIZE = 100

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

        # Fetch newest-first for efficient bounded queries, then return chronological
        # order so clients can render the page without re-sorting.
        page = list(
            messages_query.select_related("sender").order_by("-pk")[: limit + 1]
        )
        has_more = len(page) > limit
        page = list(reversed(page[:limit]))
        return Response({
            "results": ReservationMessageSerializer(page, many=True).data,
            "has_more": has_more,
            "next_before": page[0].pk if has_more and page else None,
        })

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
        return Response(
            ReservationMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )
