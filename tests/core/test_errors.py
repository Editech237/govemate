"""Error-envelope tests: every API error uses the predictable shape."""

import pytest

pytestmark = pytest.mark.django_db


def test_unauthorized_uses_envelope(api_client):
    resp = api_client.get("/api/v1/auth/me/")
    assert resp.status_code == 401
    body = resp.json()
    assert set(body) == {"error"}
    assert "code" in body["error"]
    assert "message" in body["error"]
    assert "details" in body["error"]


def test_validation_error_uses_envelope(api_client):
    resp = api_client.post(
        "/api/v1/auth/register/",
        {"email": "not-an-email", "password": "x"},
        format="json",
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "email" in body["error"]["details"]
