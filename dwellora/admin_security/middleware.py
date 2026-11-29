from datetime import datetime, timedelta, timezone as datetime_timezone

from django.conf import settings
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin
from django.http import HttpResponseNotFound

from .models import AdminMFADevice


class AdminMFARequiredMiddleware(MiddlewareMixin):
    """Require a recent TOTP/recovery-code verification for every admin view."""

    EXEMPT_SUFFIXES = ("/login/", "/mfa/setup/", "/mfa/verify/")
    SESSION_MAX_AGE = timedelta(minutes=15)

    def process_view(self, request, view_func, view_args, view_kwargs):
        prefix = "/" + settings.ADMIN_URL.strip("/") + "/"
        if not request.path.startswith(prefix):
            return None
        if request.path.endswith(self.EXEMPT_SUFFIXES):
            return None
        user = request.user
        if not user.is_authenticated:
            return None  # Let Django's admin login handle anonymous users.
        if not user.is_active or not user.is_staff:
            return HttpResponseNotFound()

        device = AdminMFADevice.objects.filter(user=user, is_confirmed=True).first()
        verified_at = request.session.get("admin_mfa_verified_at")
        verified_device_id = request.session.get("admin_mfa_device_id")
        if device and verified_at and verified_device_id == device.pk:
            try:
                verified_time = datetime.fromtimestamp(float(verified_at), tz=datetime_timezone.utc)
            except (TypeError, ValueError, OverflowError):
                verified_time = None
            if verified_time and timezone.now() - verified_time < self.SESSION_MAX_AGE:
                return None

        request.session.pop("admin_mfa_verified_at", None)
        request.session.pop("admin_mfa_device_id", None)
        target = "admin-mfa-verify" if device else "admin-mfa-setup"
        return redirect(target)
