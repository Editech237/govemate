"""Test settings. A throwaway database is created by the test runner."""

from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = "test-secret-key-that-is-longer-than-32-bytes-for-jwt"
ALLOWED_HOSTS = ["testserver"]

DATABASES["default"].update(
    {
        "NAME": "govmate_test",
        "USER": "root",
        "PASSWORD": "",
        "HOST": "localhost",
        "PORT": "26257",
        "CONN_MAX_AGE": 0,
    }
)

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "chat": "10000/hour",
    "uploads": "10000/hour",
    "anon": "10000/hour",
}
