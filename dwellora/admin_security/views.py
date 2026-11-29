import secrets
from datetime import timedelta

import pyotp
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone

from .crypto import decrypt_secret, encrypt_secret
from .models import AdminMFADevice


def _staff_only(request):
    return request.user.is_authenticated and request.user.is_active and request.user.is_staff


def _new_recovery_codes():
    return [secrets.token_hex(8).upper() for _ in range(10)]


@login_required
def setup(request):
    if not _staff_only(request):
        return HttpResponseForbidden()
    device = AdminMFADevice.objects.filter(user=request.user, is_confirmed=True).first()
    if device:
        return redirect("admin-mfa-verify")

    secret = request.session.get("admin_mfa_pending_secret")
    if not secret:
        secret = pyotp.random_base32()
        request.session["admin_mfa_pending_secret"] = secret

    error = None
    recovery_codes = None
    if request.method == "POST":
        code = request.POST.get("code", "").strip().replace(" ", "")
        totp = pyotp.TOTP(secret)
        if totp.verify(code, valid_window=1):
            recovery_codes = _new_recovery_codes()
            device, _ = AdminMFADevice.objects.update_or_create(
                user=request.user,
                defaults={
                    "encrypted_secret": encrypt_secret(secret),
                    "is_confirmed": True,
                    "last_verified_counter": totp.timecode(timezone.now()),
                    "failed_attempts": 0,
                    "locked_until": None,
                    "recovery_codes": [make_password(value) for value in recovery_codes],
                },
            )
            request.session.pop("admin_mfa_pending_secret", None)
            request.session["admin_mfa_verified_at"] = timezone.now().timestamp()
            request.session["admin_mfa_device_id"] = device.pk
            return render(request, "admin_security/setup_complete.html", {"recovery_codes": recovery_codes})
        error = "That code could not be verified. Check your authenticator and try again."

    provisioning_uri = pyotp.TOTP(secret).provisioning_uri(name=request.user.get_username(), issuer_name="Dwellora Admin")
    return render(request, "admin_security/setup.html", {"secret": secret, "provisioning_uri": provisioning_uri, "error": error})


@login_required
@transaction.atomic
def verify(request):
    if not _staff_only(request):
        return HttpResponseForbidden()
    device = AdminMFADevice.objects.select_for_update().filter(user=request.user, is_confirmed=True).first()
    if not device:
        return redirect("admin-mfa-setup")

    error = None
    if request.method == "POST":
        now = timezone.now()
        if device.locked_until and device.locked_until > now:
            error = "Verification is temporarily locked. Try again later."
        else:
            supplied = request.POST.get("code", "").strip().replace(" ", "")[:32]
            accepted_counter = None
            if len(supplied) == 6 and supplied.isdigit():
                totp = pyotp.TOTP(decrypt_secret(device.encrypted_secret))
                current_counter = totp.timecode(now)
                for counter in (current_counter - 1, current_counter, current_counter + 1):
                    if counter > device.last_verified_counter and secrets.compare_digest(totp.generate_otp(counter), supplied):
                        accepted_counter = counter
                        break

            if accepted_counter is not None:
                device.last_verified_counter = accepted_counter
                device.failed_attempts = 0
                device.locked_until = None
                device.save(update_fields=["last_verified_counter", "failed_attempts", "locked_until", "updated_at"])
                request.session["admin_mfa_verified_at"] = now.timestamp()
                request.session["admin_mfa_device_id"] = device.pk
                return redirect("admin:index")

            # Recovery codes are single-use and stored only as password hashes.
            matched_index = next((i for i, hashed in enumerate(device.recovery_codes) if check_password(supplied, hashed)), None)
            if matched_index is not None:
                codes = list(device.recovery_codes)
                codes.pop(matched_index)
                device.recovery_codes = codes
                device.failed_attempts = 0
                device.locked_until = None
                device.save(update_fields=["recovery_codes", "failed_attempts", "locked_until", "updated_at"])
                request.session["admin_mfa_verified_at"] = now.timestamp()
                request.session["admin_mfa_device_id"] = device.pk
                return redirect("admin:index")

            device.failed_attempts += 1
            if device.failed_attempts >= 5:
                device.failed_attempts = 0
                device.locked_until = now + timedelta(minutes=15)
            device.save(update_fields=["failed_attempts", "locked_until", "updated_at"])
            error = "Invalid code. Check the code or use an unused recovery code."

    return render(request, "admin_security/verify.html", {"error": error, "next": request.GET.get("next", "")})
