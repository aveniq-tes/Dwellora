from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import Profile


class JwtLifecycleSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = Profile.objects.create_user(
            username="jwt_lifecycle_user",
            email="jwt-lifecycle@example.com",
            password="Strong-password-982!",
        )
        self.client = APIClient()

    def obtain_tokens(self):
        response = self.client.post(
            "/api/auth/token/",
            {"username": self.user.username, "password": "Strong-password-982!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["access"], response.data["refresh"]

    def test_refresh_rotates_and_blacklists_previous_token(self):
        _, refresh = self.obtain_tokens()
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("refresh", response.data)
        new_refresh = response.data["refresh"]
        self.assertNotEqual(refresh, new_refresh)

        old_refresh_response = self.client.post(
            "/api/auth/token/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(old_refresh_response.status_code, 401)

    def test_blacklisted_refresh_token_cannot_be_refreshed(self):
        _, refresh = self.obtain_tokens()
        blacklist_response = self.client.post(
            "/api/auth/token/blacklist/", {"refresh": refresh}, format="json"
        )
        self.assertIn(blacklist_response.status_code, (200, 205))
        refresh_response = self.client.post(
            "/api/auth/token/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_jwt_lifecycle_configuration(self):
        from django.conf import settings
        config = settings.SIMPLE_JWT
        self.assertTrue(config["ROTATE_REFRESH_TOKENS"])
        self.assertTrue(config["BLACKLIST_AFTER_ROTATION"])
        self.assertEqual(config["ACCESS_TOKEN_LIFETIME"].total_seconds(), 600)
