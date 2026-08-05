"""Production settings. All values must come from the environment."""

import os

from .base import *  # noqa: F401,F403

DEBUG = False

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")

DATABASES["default"].update(
    {
        "ENGINE": "django_cockroachdb",
        "NAME": os.environ.get("COCKROACHDB_NAME", "govmate"),
        "USER": os.environ.get("COCKROACHDB_USER", ""),
        "PASSWORD": os.environ.get("COCKROACHDB_PASSWORD", ""),
        "HOST": os.environ.get("COCKROACHDB_HOST", ""),
        "PORT": os.environ.get("COCKROACHDB_PORT", "26257"),
        "OPTIONS": {"ssl": "require"},
        "CONN_MAX_AGE": 60,
    }
)

SECURE_SSL_REDIRECT = not env_bool("DJANGO_INSECURE", False)
SESSION_COOKIE_SECURE = not env_bool("DJANGO_INSECURE", False)
CSRF_COOKIE_SECURE = not env_bool("DJANGO_INSECURE", False)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Restrict CORS in production. Frontend origin(s) come from env.
CORS_ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o]
CORS_ALLOW_ALL_ORIGINS = False
