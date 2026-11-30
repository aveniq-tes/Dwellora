from django.test import SimpleTestCase
from django.conf import settings


class AdminRouteConfigurationTests(SimpleTestCase):
    def test_admin_route_is_not_the_conventional_path(self):
        self.assertNotEqual(settings.ADMIN_URL.strip("/"), "admin")
        self.assertTrue(settings.ADMIN_URL.endswith("/"))

    def test_route_uses_only_one_segment(self):
        self.assertNotIn("/", settings.ADMIN_URL.strip("/"))
