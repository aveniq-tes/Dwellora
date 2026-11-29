import base64
import hashlib

from cryptography.fernet import Fernet
from django.conf import settings


def _fernet():
    # Derive a stable encryption key from the deployment SECRET_KEY. Rotating
    # SECRET_KEY requires re-enrolling admin MFA devices.
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(secret):
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_secret(encrypted_secret):
    return _fernet().decrypt(encrypted_secret.encode("ascii")).decode("utf-8")
