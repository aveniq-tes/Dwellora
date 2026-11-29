from django.conf import settings
from django.contrib import admin
from django.http import Http404, JsonResponse
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


def health_check(request):
    """Lightweight process-level health endpoint; database health is tested separately."""
    return JsonResponse({"status": "ok", "service": "dwellora-api"})


def hidden_admin_not_found(request):
    raise Http404


admin_patterns = [
    path("", include(admin.site.urls)),
]
urlpatterns = [
    # Keep the conventional endpoint dark; do not redirect or reveal the real path.
    path("admin/", hidden_admin_not_found, name="hidden-admin-not-found"),
    path(settings.ADMIN_URL, include("admin_security.urls")),
    path(settings.ADMIN_URL, include(admin_patterns)),
    path("health/", health_check, name="health-check"),
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/accounts/", include("accounts.urls")),
    path("api/property/", include("property.urls")),
    path("api/booking/", include("booking.urls")),
    path("api/services/", include("services.urls")),
]
