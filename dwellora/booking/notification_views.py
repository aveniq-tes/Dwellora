from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .messaging_models import ReservationNotification
from .notification_serializers import ReservationNotificationSerializer


class ReservationNotificationInboxView(APIView):
    """Paginated inbox containing only events addressed to the current user."""

    permission_classes = [permissions.IsAuthenticated]
    DEFAULT_PAGE_SIZE = 25
    MAX_PAGE_SIZE = 50

    def get(self, request):
        raw_limit = request.query_params.get("limit", self.DEFAULT_PAGE_SIZE)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            raise ValidationError({"limit": "Enter a valid page size."})
        if limit < 1:
            raise ValidationError({"limit": "Page size must be at least 1."})
        limit = min(limit, self.MAX_PAGE_SIZE)

        notifications = ReservationNotification.objects.filter(
            recipient=request.user
        ).select_related("message", "message__sender", "status_event", "status_event__actor")
        raw_before = request.query_params.get("before")
        if raw_before is not None:
            try:
                before_id = int(raw_before)
            except (TypeError, ValueError):
                raise ValidationError({"before": "Enter a valid notification cursor."})
            if before_id < 1:
                raise ValidationError({"before": "Enter a valid notification cursor."})
            notifications = notifications.filter(pk__lt=before_id)

        page = list(notifications.order_by("-created_at", "-pk")[: limit + 1])
        has_more = len(page) > limit
        page = page[:limit]
        unread_count = ReservationNotification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).count()
        return Response({
            "results": ReservationNotificationSerializer(page, many=True).data,
            "has_more": has_more,
            "next_before": page[-1].pk if has_more and page else None,
            "unread_count": unread_count,
        })


class ReservationNotificationReadView(APIView):
    """Mark one notification read without changing conversation read receipts."""

    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        notification = get_object_or_404(
            ReservationNotification.objects.select_for_update(),
            pk=pk,
            recipient=request.user,
        )
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response({
            "id": notification.pk,
            "read_at": notification.read_at,
        })
