"""
CollabDocs Django Settings
--------------------------
Reads all secrets from .env via django-environ.
Never hardcode credentials here.
"""

import environ
from pathlib import Path

# ---------------------------------------------------------------------------
# Base directory & environment
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")  # reads the .env file in project root

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = ["*"]  # Restrict this in production


# ---------------------------------------------------------------------------
# Installed apps
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.auth",          # required by DRF for Permission model
    "django.contrib.contenttypes",  # required by django.contrib.auth
    "django.contrib.staticfiles",
    "rest_framework",
    "api.apps.ApiConfig",           # our app — uses AppConfig to wire signals
]


# ---------------------------------------------------------------------------
# Middleware  — custom request logger is first so it times every request
# ---------------------------------------------------------------------------
MIDDLEWARE = [
    "api.middleware.RequestLoggingMiddleware",   # ← custom (logs method/path/status/ms)
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# ---------------------------------------------------------------------------
# URL configuration
# ---------------------------------------------------------------------------
ROOT_URLCONF = "collabdocs.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "collabdocs.wsgi.application"


# ---------------------------------------------------------------------------
# Database — PostgreSQL via docker-compose, credentials from .env
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST"),
        "PORT": env("DB_PORT"),
    }
}


# ---------------------------------------------------------------------------
# Django REST Framework — CSRF disabled for Postman testing
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],    # no auth required
    "DEFAULT_PERMISSION_CLASSES": [],         # all endpoints are public
}

# Disable CSRF globally so Postman can POST without tokens
CSRF_TRUSTED_ORIGINS = ["http://localhost:8000"]


# ---------------------------------------------------------------------------
# Internationalisation / static files
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"