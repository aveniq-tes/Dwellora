from rest_framework.throttling import SimpleRateThrottle


class UploadScopedRateThrottle(SimpleRateThrottle):
    """Apply dedicated upload rates only to POSTs, not photo/evidence reads."""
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
