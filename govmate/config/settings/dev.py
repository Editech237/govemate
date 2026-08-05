"""Development settings. Local CockroachDB, verbose output, .env loading."""

import os

from dotenv import load_dotenv

from .base import BASE_DIR, DATABASES, env_bool  # noqa: F401  (env_bool re-exported)

load_dotenv(BASE_DIR / ".env")

from .base import *  # noqa: F401,F403,E402

DEBUG = True
ALLOWED_HOSTS = ["*"]

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "insecure-dev-secret-key")

DATABASES["default"].update(
    {
        "ENGINE": "django_cockroachdb",
        "NAME": os.environ.get("COCKROACHDB_NAME", "govmate"),
        "USER": os.environ.get("COCKROACHDB_USER", "root"),
        "PASSWORD": os.environ.get("COCKROACHDB_PASSWORD", ""),
        "HOST": os.environ.get("COCKROACHDB_HOST", "localhost"),
        "PORT": os.environ.get("COCKROACHDB_PORT", "26257"),
        "CONN_MAX_AGE": 60,
    }
)

CORS_ALLOW_ALL_ORIGINS = True
