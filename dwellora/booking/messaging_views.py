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
        messages = (
            ReservationMessage.objects.filter(reservation=reservation)
            .select_related("sender")
            .order_by("created_at", "pk")[:200]
        )
        return Response(ReservationMessageSerializer(messages, many=True).data)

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
