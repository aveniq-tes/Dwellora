from django.conf import settings
from django.db import models


class AdminMFADevice(models.Model):
    """Encrypted TOTP credential and one-time recovery codes for a staff account."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="admin_mfa_device")
    encrypted_secret = models.TextField()
    is_confirmed = models.BooleanField(default=False)
    last_verified_counter = models.BigIntegerField(default=-1)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    recovery_codes = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Admin MFA for {self.user}"
