"""Stateless Django settings for SyncGaze GazeLead (pure PyMongo storage)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "syncgaze-gazelead-local-dev-key-change-in-production-9f4c2a",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")
    if h.strip()
] or ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "gazelead.apps.GazeleadConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "gazelead" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Pure PyMongo architecture — no Django SQL ORM database required.
DATABASES = {}

# Signed cookie sessions avoid SQLite/ORM dependency.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Allow embedded IDE / Workspace preview iframes to render the workspace cleanly.
X_FRAME_OPTIONS = "ALLOWALL"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# GazeLead runtime configuration
MONGODB_URI = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DB_NAME = os.environ.get("MONGODB_DB_NAME", "syncgaze_gazelead").strip()
GAZELEAD_TEST_MODE = os.environ.get("GAZELEAD_TEST_MODE", "0") == "1"
GAZELEAD_STORE_PATH = Path(
    os.environ.get("GAZELEAD_STORE_PATH", str(BASE_DIR / "data" / "gazelead_store.json"))
)
GAZELEAD_ENCRYPTION_KEY = os.environ.get(
    "GAZELEAD_ENCRYPTION_KEY",
    "syncgaze-gazelead-aes-vault-local-key-2026",
)
SYNCGAZE_SSO_SECRET = os.environ.get("SYNCGAZE_SSO_SECRET", "").strip()
GAZELEAD_WEBHOOK_SECRET = os.environ.get(
    "GAZELEAD_WEBHOOK_SECRET", "syncgaze-webhook-dev-secret"
).strip()
ENABLE_SCHEDULER = os.environ.get("ENABLE_SCHEDULER", "0") == "1"

# Secure proxy header for Nginx TLS termination
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Public Chrome Extension directory
CHROME_EXTENSION_DIR = BASE_DIR / "chrome_extension"
