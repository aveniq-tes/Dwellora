from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Profile
from property.models import Property
from property.listing_models import Listing
from property.upload_throttles import EvidenceUploadThrottle, ListingPhotoUploadThrottle


UPLOAD_LIMIT_SETTINGS = {
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min", "user": "300/min", "listing_photo_upload": "1/hour", "evidence_upload": "1/hour",
    },
}


class UploadEndpointThrottleTests(TestCase):
    @override_settings(REST_FRAMEWORK=UPLOAD_LIMIT_SETTINGS)
    def test_throttle_rates_respect_active_settings(self):
        self.assertEqual(ListingPhotoUploadThrottle().rate, "1/hour")
        self.assertEqual(EvidenceUploadThrottle().rate, "1/hour")

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = Profile.objects.create_user(username="upload-throttle", password="Strong-password-1!")
        self.client.force_authenticate(self.user)
        prop = Property.objects.create(title="Throttle Test", property_type="Apartment", region="Greater Accra", city="Accra")
        self.listing = Listing.objects.create(property=prop, lister=self.user, offer_type="rent", headline="Throttle listing", price="1500.00", currency="GHS", billing_period="month", costs_disclosed=True)

    @override_settings(REST_FRAMEWORK=UPLOAD_LIMIT_SETTINGS)
    def test_photo_upload_has_dedicated_rate_and_get_not_counted(self):
        url = f"/api/property/listings/{self.listing.pk}/photos/"
        first = self.client.post(url, {}, format="multipart")
        self.assertEqual(first.status_code, 400)
        second = self.client.post(url, {}, format="multipart")
        self.assertEqual(second.status_code, 429)
        # GET requests are not counted against the dedicated upload scope.
        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(REST_FRAMEWORK=UPLOAD_LIMIT_SETTINGS)
    def test_evidence_upload_has_dedicated_rate(self):
        url = "/api/property/evidence/"
        first = self.client.post(url, {}, format="multipart")
        self.assertEqual(first.status_code, 400)
        second = self.client.post(url, {}, format="multipart")
        self.assertEqual(second.status_code, 429)
