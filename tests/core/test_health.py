"""Health-check endpoint tests."""

import pytest

pytestmark = pytest.mark.django_db


def test_health_returns_ok(api_client):
    resp = api_client.get("/health/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"
