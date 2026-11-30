"""Rate-limit policies for abuse-sensitive public API endpoints."""
from rest_framework.throttling import ScopedRateThrottle


class AuthScopedThrottle(ScopedRateThrottle):
    scope = "auth"


class RegistrationThrottle(ScopedRateThrottle):
    scope = "registration"
