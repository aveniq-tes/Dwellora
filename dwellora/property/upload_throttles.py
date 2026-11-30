from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class UploadScopedRateThrottle(SimpleRateThrottle):
    """Apply dedicated upload rates only to POSTs, not photo/evidence reads.

    Resolve rates from the active Django settings at instance creation. DRF's
    default SimpleRateThrottle rate mapping is cached at import time, which can
    make overridden settings (including test overrides) ineffective.
    """

    def get_rate(self):
        framework_settings = getattr(settings, "REST_FRAMEWORK", {})
        rates = framework_settings.get("DEFAULT_THROTTLE_RATES", {})
        return rates.get(self.scope)

    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = request.user.pk
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class ListingPhotoUploadThrottle(UploadScopedRateThrottle):
    scope = "listing_photo_upload"


class EvidenceUploadThrottle(UploadScopedRateThrottle):
    scope = "evidence_upload"
