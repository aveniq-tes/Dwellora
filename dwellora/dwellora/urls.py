from django.conf import settings
from django.contrib import admin
from django.http import Http404, JsonResponse
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView, TokenBlacklistView
from rest_framework.throttling import ScopedRateThrottle


class RateLimitedTokenObtainPairView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class RateLimitedTokenRefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class RateLimitedTokenBlacklistView(TokenBlacklistView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


def health_check(request):
    """Lightweight process-level health endpoint; database health is tested separately."""
    return JsonResponse({"status": "ok", "service": "dwellora-api"})


def hidden_admin_not_found(request):
    raise Http404


urlpatterns = [
    # Keep the conventional endpoint dark; do not redirect or reveal the real path.
    path("admin/", hidden_admin_not_found, name="hidden-admin-not-found"),
    path(settings.ADMIN_URL, include("admin_security.urls")),
    path(settings.ADMIN_URL, admin.site.urls),
    path("health/", health_check, name="health-check"),
    path("api/auth/token/", RateLimitedTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", RateLimitedTokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/token/blacklist/", RateLimitedTokenBlacklistView.as_view(), name="token_blacklist"),
    path("api/accounts/", include("accounts.urls")),
    path("api/property/", include("property.urls")),
    path("api/booking/", include("booking.urls")),
    path("api/services/", include("services.urls")),
]
