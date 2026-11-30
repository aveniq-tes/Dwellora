from django.test import SimpleTestCase
from django.conf import settings


class ApiRateLimitConfigurationTests(SimpleTestCase):
    def test_global_api_throttles_are_enabled(self):
        classes = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
        self.assertIn("rest_framework.throttling.AnonRateThrottle", classes)
        self.assertIn("rest_framework.throttling.UserRateThrottle", classes)

    def test_sensitive_endpoint_rates_are_defined(self):
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        self.assertEqual(rates["anon"], "60/min")
        self.assertEqual(rates["user"], "300/min")
        self.assertEqual(rates["auth"], "5/min")
        self.assertEqual(rates["registration"], "5/hour")
