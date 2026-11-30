from rest_framework.throttling import ScopedRateThrottle


class UploadScopedRateThrottle(ScopedRateThrottle):
    """Apply dedicated upload rates only to POSTs, not photo/evidence reads."""
    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        return super().allow_request(request, view)


class ListingPhotoUploadThrottle(UploadScopedRateThrottle):
    scope = "listing_photo_upload"


class EvidenceUploadThrottle(UploadScopedRateThrottle):
    scope = "evidence_upload"
