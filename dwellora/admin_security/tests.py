import pyotp
from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from .crypto import decrypt_secret, encrypt_secret
from .models import AdminMFADevice


class AdminAccessSecurityTests(TestCase):
    def setUp(self):
        self.staff = Profile.objects.create_superuser(
            username="secure-admin",
            password="a-strong-test-password",
            bio="Operations administrator",
        )
        self.admin_root = f"/{settings.ADMIN_URL}"

    def test_conventional_admin_url_is_not_exposed(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 404)

    def test_hidden_admin_requires_staff_login_then_mfa_enrolment(self):
        response = self.client.get(self.admin_root)
        self.assertEqual(response.status_code, 302)
        self.assertIn(f"/{settings.ADMIN_URL}login/", response.url)

        self.client.force_login(self.staff)
        response = self.client.get(self.admin_root)
        self.assertRedirects(response, reverse("admin-mfa-setup"))

    def test_non_staff_user_cannot_open_admin_or_mfa_setup(self):
        user = Profile.objects.create_user(username="ordinary-user", password="test-password", bio="Regular user")
        self.client.force_login(user)
        response = self.client.get(self.admin_root)
        self.assertEqual(response.status_code, 404)
        response = self.client.get(reverse("admin-mfa-setup"))
        self.assertEqual(response.status_code, 403)

    def test_setup_requires_valid_totp_and_issues_recovery_codes_once(self):
        self.client.force_login(self.staff)
        setup_url = reverse("admin-mfa-setup")
        page = self.client.get(setup_url)
        self.assertEqual(page.status_code, 200)
        secret = self.client.session["admin_mfa_pending_secret"]
        response = self.client.post(setup_url, {"code": pyotp.TOTP(secret).now()})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Two-step verification enabled")
        device = AdminMFADevice.objects.get(user=self.staff)
        self.assertTrue(device.is_confirmed)
        self.assertEqual(decrypt_secret(device.encrypted_secret), secret)
        self.assertEqual(len(device.recovery_codes), 10)
        self.assertIn("admin_mfa_verified_at", self.client.session)

    def test_unverified_staff_is_redirected_to_second_factor(self):
        secret = pyotp.random_base32()
        AdminMFADevice.objects.create(user=self.staff, encrypted_secret=encrypt_secret(secret), is_confirmed=True)
        self.client.force_login(self.staff)
        response = self.client.get(self.admin_root)
        self.assertRedirects(response, reverse("admin-mfa-verify"))

    def test_totp_verification_is_single_use_and_unlocks_admin(self):
        secret = pyotp.random_base32()
        device = AdminMFADevice.objects.create(
            user=self.staff,
            encrypted_secret=encrypt_secret(secret),
            is_confirmed=True,
            last_verified_counter=-1,
        )
        self.client.force_login(self.staff)
        verify_url = reverse("admin-mfa-verify")
        code = pyotp.TOTP(secret).now()
        response = self.client.post(verify_url, {"code": code})
        self.assertRedirects(response, self.admin_root)
        device.refresh_from_db()
        self.assertGreaterEqual(device.last_verified_counter, 0)
        self.assertIn("admin_mfa_verified_at", self.client.session)
        self.assertEqual(self.client.session["admin_mfa_device_id"], device.pk)

        # The same time-step code cannot be replayed, even on the verification URL.
        replay = self.client.post(verify_url, {"code": code})
        self.assertEqual(replay.status_code, 200)
        self.assertContains(replay, "Invalid code")

    def test_resetting_device_invalidates_existing_verified_session(self):
        secret = pyotp.random_base32()
        device = AdminMFADevice.objects.create(user=self.staff, encrypted_secret=encrypt_secret(secret), is_confirmed=True)
        self.client.force_login(self.staff)
        session = self.client.session
        session["admin_mfa_verified_at"] = timezone.now().timestamp()
        session["admin_mfa_device_id"] = device.pk
        session.save()
        device.delete()
        response = self.client.get(self.admin_root)
        self.assertRedirects(response, reverse("admin-mfa-setup"))

    def test_five_failed_attempts_lock_verification(self):
        secret = pyotp.random_base32()
        device = AdminMFADevice.objects.create(user=self.staff, encrypted_secret=encrypt_secret(secret), is_confirmed=True)
        self.client.force_login(self.staff)
        verify_url = reverse("admin-mfa-verify")
        for _ in range(5):
            response = self.client.post(verify_url, {"code": "not-a-code"})
        response = self.client.post(verify_url, {"code": "not-a-code"})
        self.assertContains(response, "temporarily locked")
        device.refresh_from_db()
        self.assertIsNotNone(device.locked_until)

    def test_recovery_codes_are_hashed_and_single_use(self):
        from django.contrib.auth.hashers import make_password
        secret = pyotp.random_base32()
        recovery = "A1B2C3D4E5"
        device = AdminMFADevice.objects.create(
            user=self.staff,
            encrypted_secret=encrypt_secret(secret),
            is_confirmed=True,
            recovery_codes=[make_password(recovery)],
        )
        self.client.force_login(self.staff)
        response = self.client.post(reverse("admin-mfa-verify"), {"code": recovery})
        self.assertRedirects(response, self.admin_root)
        device.refresh_from_db()
        self.assertEqual(device.recovery_codes, [])


class AdminRouteConfigurationTests(TestCase):
    def setUp(self):
        self.staff = Profile.objects.create_superuser(
            username="axes-admin-test",
            password="a-strong-test-password",
            bio="Rate limit test administrator",
        )
        self.admin_root = f"/{settings.ADMIN_URL}"

    def test_admin_route_is_not_conventional_and_is_single_segment(self):
        self.assertNotEqual(settings.ADMIN_URL.strip("/"), "admin")
        self.assertTrue(settings.ADMIN_URL.endswith("/"))
        self.assertNotIn("/", settings.ADMIN_URL.strip("/"))

    def test_admin_password_login_is_rate_limited(self):
        login_url = f"{self.admin_root}login/"
        for attempt in range(5):
            response = self.client.post(login_url, {
                "username": self.staff.username,
                "password": "wrong-password",
            })
        self.assertEqual(response.status_code, 429)
        locked = self.client.post(login_url, {
            "username": self.staff.username,
            "password": "a-strong-test-password",
        })
        self.assertEqual(locked.status_code, 429)
