from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateEvidenceStorage(FileSystemStorage):
    """Filesystem storage intentionally has no public URL."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("location", settings.PRIVATE_EVIDENCE_ROOT)
        kwargs.setdefault("base_url", None)
        super().__init__(*args, **kwargs)

    def url(self, name):
        raise ValueError("Private evidence files do not have public URLs.")


class PrivateListingPhotoStorage(FileSystemStorage):
    """Listing photos are delivered through an authorization-aware API route."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("location", settings.PRIVATE_LISTING_PHOTOS_ROOT)
        kwargs.setdefault("base_url", None)
        super().__init__(*args, **kwargs)

    def url(self, name):
        raise ValueError("Listing photos do not have direct public URLs.")
