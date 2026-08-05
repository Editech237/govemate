"""Auth registration and profile API tests."""

import pytest

pytestmark = pytest.mark.django_db


REGISTER_URL = "/api/v1/auth/register/"
LOGIN_URL = "/api/v1/auth/login/"
ME_URL = "/api/v1/auth/me/"


def test_register_creates_citizen(api_client):
    resp = api_client.post(
        REGISTER_URL,
        {
            "email": "new@example.com",
            "password": "secure-pass-123",
            "first_name": "Ada",
            "preferred_language": "fr",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    body = resp.json()
    assert body["email"] == "new@example.com"
    assert body["role"] == "citizen"
    assert "password" not in body


def test_register_rejects_short_password(api_client):
    resp = api_client.post(
        REGISTER_URL, {"email": "x@example.com", "password": "short"}, format="json"
    )
    assert resp.status_code == 400
    body = resp.json()
    assert "error" in body
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "password" in body["error"]["details"]


def test_register_rejects_duplicate_email(api_client, citizen):
    resp = api_client.post(
        REGISTER_URL,
        {"email": citizen.email, "password": "another-pass-123"},
        format="json",
    )
    assert resp.status_code in (400, 409)


def test_login_returns_tokens(api_client, citizen):
    resp = api_client.post(
        LOGIN_URL, {"email": citizen.email, "password": "correct-horse-battery"}, format="json"
    )
    assert resp.status_code == 200, resp.data
    body = resp.json()
    assert "access" in body
    assert "refresh" in body


def test_me_requires_auth(api_client):
    assert api_client.get(ME_URL).status_code == 401


def test_me_returns_profile(auth_client, citizen):
    resp = auth_client.get(ME_URL)
    assert resp.status_code == 200
    assert resp.json()["email"] == citizen.email


def test_me_update_preferred_language(auth_client):
    resp = auth_client.patch(ME_URL, {"preferred_language": "fr"}, format="json")
    assert resp.status_code == 200
    assert resp.json()["preferred_language"] == "fr"
