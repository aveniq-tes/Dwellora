"""Django settings for Dwellora.

Environment variables are documented in the repository's .env.example.
Local development defaults to SQLite; production database credentials must
be supplied through environment variables.
"""
from pathlib import Path
from datetime import timedelta
import re
from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = config("DJANGO_DEBUG", default=False, cast=bool)
SECRET_KEY = config("DJANGO_SECRET_KEY", default="django-insecure-local-only-change-me")
if not DEBUG and (SECRET_KEY.startswith("django-insecure-") or len(SECRET_KEY) < 50):
    raise ImproperlyConfigured("Production requires a strong DJANGO_SECRET_KEY of at least 50 characters.")
ALLOWED_HOSTS = config("DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.forms",
    "unfold.contrib.inlines",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "content",
    "admin_security",
    "accounts",
    "apartments",
    "booking",
    "hostels",
    "hotels",
    "houses",
    "location",
    "property",
    "rentals",
    "services",
    "verification",
    "feedback",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "admin_security.middleware.AdminMFARequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "dwellora.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION = "dwellora.wsgi.application"
ASGI_APPLICATION = "dwellora.asgi.application"

DB_ENGINE = config("DJANGO_DB_ENGINE", default="django.db.backends.sqlite3")
if DB_ENGINE == "django.db.backends.sqlite3":
    DATABASES = {"default": {"ENGINE": DB_ENGINE, "NAME": config("DB_NAME", default=str(BASE_DIR / "db.sqlite3"))}}
else:
    DATABASES = {
        "default": {
            "ENGINE": DB_ENGINE,
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER", default=""),
            "PASSWORD": config("DB_PASSWORD", default=""),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
            "CONN_MAX_AGE": config("DB_CONN_MAX_AGE", default=60, cast=int),
        }
    }

AUTH_USER_MODEL = "accounts.Profile"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1  # hours
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ADMIN = True
AXES_VERBOSE = False
AXES_LOGGER = "axes.watch_login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = config("DJANGO_TIME_ZONE", default="Africa/Accra")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_EVIDENCE_ROOT = config("PRIVATE_EVIDENCE_ROOT", default=str(BASE_DIR / "private-evidence"))
PRIVATE_LISTING_PHOTOS_ROOT = config("PRIVATE_LISTING_PHOTOS_ROOT", default=str(BASE_DIR / "private-listing-photos"))
EVIDENCE_SCAN_ENABLED = config("EVIDENCE_SCAN_ENABLED", default=not DEBUG, cast=bool)
if not DEBUG and not EVIDENCE_SCAN_ENABLED:
    raise ImproperlyConfigured("Evidence malware scanning cannot be disabled in production.")
EVIDENCE_SCAN_HOST = config("EVIDENCE_SCAN_HOST", default="127.0.0.1")
EVIDENCE_SCAN_PORT = config("EVIDENCE_SCAN_PORT", default=3310, cast=int)
EVIDENCE_SCAN_TIMEOUT = config("EVIDENCE_SCAN_TIMEOUT", default=15, cast=int)
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

_admin_url_value = config("DJANGO_ADMIN_URL", default="")
if not _admin_url_value and DEBUG:
    _admin_url_value = "operations-console"
ADMIN_URL = _admin_url_value.strip("/")
if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ADMIN_URL) or ADMIN_URL.lower() == "admin":
    raise ImproperlyConfigured("DJANGO_ADMIN_URL must be one path segment using letters, numbers, hyphens or underscores.")
if not DEBUG and (len(ADMIN_URL) < 32 or ADMIN_URL.lower().startswith("replace")):
    raise ImproperlyConfigured("Production requires DJANGO_ADMIN_URL to be a secret path segment of at least 32 characters.")
ADMIN_URL += "/"
LOGIN_URL = f"/{ADMIN_URL}login/"

CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default="", cast=Csv())
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "300/min",
        "auth": "5/min",
        "registration": "5/hour",
        "property_review": "5/hour",
        "property_comment": "10/hour",
        "property_interaction": "20/hour",
        "property_report": "10/hour",
        "reservation_hold": "10/hour",
        "reservation_message": "30/hour",\n        "listing_photo_upload": "30/hour",\n        "evidence_upload": "10/hour",
    },
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "rest_framework.schemas.openapi.AutoSchema",
}


SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SESSION_COOKIE_SECURE = config("SESSION_COOKIE_SECURE", default=True, cast=bool)
    CSRF_COOKIE_SECURE = config("CSRF_COOKIE_SECURE", default=True, cast=bool)
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=31536000, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = config("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False, cast=bool)
    SECURE_HSTS_PRELOAD = config("SECURE_HSTS_PRELOAD", default=False, cast=bool)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


UNFOLD = {
    "SITE_TITLE": "Dwellora Admin",
    "SITE_HEADER": "Dwellora",
    "SITE_SUBHEADER": "Marketplace operations",
    "SITE_SYMBOL": "home_work",
    "SITE_URL": "/",
    "DASHBOARD_CALLBACK": "content.dashboard.dashboard_callback",
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": False,
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Workspace",
                "separator": True,
                "collapsible": False,
                "items": [
                    {"title": "Dashboard", "icon": "dashboard", "link": f"/{ADMIN_URL}"},
                ],
            },
            {
                "title": "Content management",
                "separator": True,
                "collapsible": True,
                "items": [
                    {"title": "Pages", "icon": "article", "link": f"/{ADMIN_URL}content/page/", "permission": "content.admin.can_view_pages"},
                    {"title": "Navigation menus", "icon": "menu", "link": f"/{ADMIN_URL}content/navigationmenu/", "permission": "content.admin.can_view_menus"},
                    {"title": "Announcements", "icon": "campaign", "link": f"/{ADMIN_URL}content/announcementbanner/", "permission": "content.admin.can_view_announcements"},
                    {"title": "FAQs", "icon": "quiz", "link": f"/{ADMIN_URL}content/faq/", "permission": "content.admin.can_view_faqs"},
                ],
            },
            {
                "title": "Marketplace",
                "separator": True,
                "collapsible": True,
                "items": [
                    {"title": "Listings", "icon": "real_estate_agent", "link": f"/{ADMIN_URL}property/listing/", "permission": "content.admin.can_view_listings"},
                    {"title": "Reservations", "icon": "calendar_month", "link": f"/{ADMIN_URL}booking/reservation/", "permission": "content.admin.can_view_reservations"},
                    {"title": "Ownership claims", "icon": "verified_user", "link": f"/{ADMIN_URL}property/propertyownership/", "permission": "content.admin.can_view_ownership_claims"},
                ],
            },
            {
                "title": "Accounts",
                "separator": True,
                "collapsible": True,
                "items": [
                    {"title": "Profiles", "icon": "group", "link": f"/{ADMIN_URL}accounts/profile/", "permission": "content.admin.can_view_profiles"},
                    {"title": "Groups", "icon": "groups", "link": f"/{ADMIN_URL}auth/group/", "permission": "content.admin.can_view_groups"},
                ],
            },
        ],
    },
}
