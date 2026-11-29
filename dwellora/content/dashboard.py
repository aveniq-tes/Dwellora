from django.db.models import Q
from django.utils import timezone

from booking.inventory_models import Reservation
from .models import AnnouncementBanner, Page


def dashboard_callback(request, context):
    now = timezone.now()
    dashboard = {}
    if request.user.has_perm("content.view_page"):
        dashboard.update({
            "published_pages": Page.objects.filter(
                status=Page.Status.PUBLISHED,
                published_at__isnull=False,
            ).count(),
            "draft_pages": Page.objects.filter(status=Page.Status.DRAFT).count(),
            "recent_pages": Page.objects.select_related("author").order_by("-updated_at")[:6],
            "can_view_pages": True,
        })
    if request.user.has_perm("content.view_announcementbanner"):
        dashboard["active_announcements"] = AnnouncementBanner.objects.filter(
            is_active=True,
            starts_at__lte=now,
        ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).count()
    if request.user.has_perm("booking.view_reservation"):
        dashboard["open_reservations"] = Reservation.objects.filter(
            status__in=[Reservation.Status.REQUESTED, Reservation.Status.HELD]
        ).count()
    context["dwellora_dashboard"] = dashboard
    return context
