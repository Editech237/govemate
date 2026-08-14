"""Base Django settings shared by every environment.

Secrets and environment-specific values are read from environment variables
(optionally loaded from a local ``.env`` file by the ``dev`` settings module).
Never commit secrets.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent

SECRET_KEY = "insecure-dev-secret-key"  # overridden in prod.py
DEBUG = False
ALLOWED_HOSTS: list[str] = []


def env_bool(name: str, default: bool = False) -> bool:
    import os

    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    # Local
    "govmate.core",
    "govmate.accounts",
    "govmate.agencies",
    "govmate.services",
    "govmate.journeys",
    "govmate.knowledge",
    "govmate.documents",
    "govmate.assistant",
    "govmate.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "govmate.config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "govmate.config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django_cockroachdb",
        "NAME": "govmate",
        "USER": "root",
        "PASSWORD": "",
        "HOST": "localhost",
        "PORT": "26257",
        "CONN_MAX_AGE": 60,
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

LOCALE_PATHS = [
    BASE_DIR / "govmate" / "locale",
]

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "govmate.core.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "chat": os.environ.get("GOVMATE_THROTTLE_CHAT", "60/hour"),
        "uploads": os.environ.get("GOVMATE_THROTTLE_UPLOADS", "30/hour"),
        "anon": os.environ.get("GOVMATE_THROTTLE_ANON", "20/hour"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": __import__("datetime").timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": __import__("datetime").timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "GovMate Africa API",
    "DESCRIPTION": "AI government-services caseworker for Cameroon.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# GovMate domain configuration ------------------------------------------------
GOVMATE_COUNTRY = "CM"
GOVMATE_SUPPORTED_LANGUAGES = ["en", "fr"]
GOVMATE_DEFAULT_LANGUAGE = "en"

# Knowledge / vector retrieval -------------------------------------------------
# Embedding backend: "hash" (deterministic, works without AWS) or "bedrock".
GOVMATE_EMBEDDING_BACKEND = env_bool("GOVMATE_EMBEDDING_BEDROCK", False) and "bedrock" or "hash"
GOVMATE_EMBEDDING_DIM = int(os.environ.get("GOVMATE_EMBEDDING_DIM", "1024"))
GOVMATE_LOCAL_STORAGE_DIR = BASE_DIR / "local_storage"
# Storage backend: "local" or "s3".
GOVMATE_STORAGE_BACKEND = os.environ.get("GOVMATE_STORAGE_BACKEND", "local")
# Optional AWS configuration (only used with "bedrock" / "s3" backends).
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
AWS_S3_BUCKET = os.environ.get("AWS_S3_BUCKET", "")
BEDROCK_EMBEDDING_MODEL_ID = os.environ.get(
    "BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0"
)

# Citizen documents ------------------------------------------------------------
GOVMATE_MAX_DOCUMENT_BYTES = int(
    os.environ.get("GOVMATE_MAX_DOCUMENT_BYTES", str(10 * 1024 * 1024))
)
GOVMATE_ALLOWED_DOCUMENT_EXTENSIONS = os.environ.get(
    "GOVMATE_ALLOWED_DOCUMENT_EXTENSIONS", "pdf,jpg,jpeg,png,doc,docx"
).split(",")

# Assistant / agent ---------------------------------------------------------
# Generator: "template" (deterministic, works without AWS) or "bedrock".
GOVMATE_AGENT_BACKEND = env_bool("GOVMATE_AGENT_BEDROCK", False) and "bedrock" or "template"
GOVMATE_SEARCH_TOP_K = int(os.environ.get("GOVMATE_SEARCH_TOP_K", "4"))
BEDROCK_AGENT_MODEL_ID = os.environ.get(
    "BEDROCK_AGENT_MODEL_ID", "anthropic.claude-sonnet-4-20250514"
)

# Structured logging ----------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "format": '{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}'
        },
        "verbose": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json" if env_bool("GOVMATE_JSON_LOGS", False) else "verbose",
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "govmate": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
