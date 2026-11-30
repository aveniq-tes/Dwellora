from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient


class ApiRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_registration_is_throttled(self):
        for _ in range(5):
            response = self.client.post("/api/accounts/profile/", {}, format="json")
            self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/accounts/profile/", {}, format="json")
        self.assertEqual(response.status_code, 429)

    def test_token_endpoint_is_throttled(self):
        for _ in range(5):
            response = self.client.post("/api/auth/token/", {"username": "missing", "password": "wrong"}, format="json")
            self.assertIn(response.status_code, (401, 400))
        response = self.client.post("/api/auth/token/", {"username": "missing", "password": "wrong"}, format="json")
        self.assertEqual(response.status_code, 429)

    def test_default_global_throttle_rates(self):
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        self.assertEqual(rates["anon"], "60/min")
        self.assertEqual(rates["user"], "300/min")
