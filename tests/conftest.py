"""Shared pytest fixtures."""

import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.fixture
def user_factory():
    def _create(**kwargs):
        defaults = {"email": "citizen@example.com", "password": "correct-horse-battery"}
        defaults.update(kwargs)
        password = defaults.pop("password")
        user = User(**defaults)
        user.set_password(password)
        user.save()
        return user

    return _create


@pytest.fixture
def citizen(user_factory):
    return user_factory(email="citizen@example.com")


@pytest.fixture
def admin_user(user_factory):
    return user_factory(email="admin@example.com", role="admin", is_staff=True)


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def auth_client(api_client, citizen):
    """APIClient with a logged-in citizen via JWT."""

    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken.for_user(citizen)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return api_client
