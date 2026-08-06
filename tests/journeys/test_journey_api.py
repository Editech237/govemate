"""Journey API tests: auth, creation, ownership, step updates, persistence."""

import pytest
from django.contrib.auth import get_user_model
from govmate.services.models import ServiceStep
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

pytestmark = pytest.mark.django_db

JOURNEYS_URL = "/api/v1/journeys/"


def _client_for(user) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def journey_service(service_factory):
    service = service_factory()
    for i in range(1, 4):
        ServiceStep.objects.create(service=service, position=i, title=f"Step {i}")
    return service


def _create_journey(client, service):
    return client.post(JOURNEYS_URL, {"service": service.slug}, format="json")


def test_create_journey_requires_auth(api_client, journey_service):
    assert _create_journey(api_client, journey_service).status_code == 401


def test_create_journey_starts_in_progress(auth_client, journey_service):
    resp = _create_journey(auth_client, journey_service)
    assert resp.status_code == 201, resp.data
    body = resp.json()
    assert body["status"] == "in_progress"
    assert len(body["steps"]) == 3
    assert body["progress_percentage"] == 0
    assert body["current_step"]["position"] == 1


def test_create_journey_invalid_service_slug(auth_client):
    resp = auth_client.post(JOURNEYS_URL, {"service": "does-not-exist"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_list_returns_only_own_journeys(auth_client, journey_service, citizen, user_factory):
    _create_journey(auth_client, journey_service)

    other = user_factory(email="other@example.com")
    other_client = _client_for(other)
    _create_journey(other_client, journey_service)

    resp = auth_client.get(JOURNEYS_URL)
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert len(results) == 1
    assert results[0]["service_slug"] == journey_service.slug


def test_retrieve_other_users_journey_404(auth_client, journey_service, user_factory):
    other = user_factory(email="other@example.com")
    other_journey = _create_journey(_client_for(other), journey_service).json()

    assert auth_client.get(f"{JOURNEYS_URL}{other_journey['id']}/").status_code == 404


def test_complete_step_updates_journey(auth_client, journey_service):
    journey = _create_journey(auth_client, journey_service).json()
    step_id = journey["steps"][0]["service_step"]
    resp = auth_client.patch(
        f"{JOURNEYS_URL}{journey['id']}/steps/{step_id}/",
        {"status": "completed"},
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["progress_percentage"] == 33
    assert body["current_step"]["position"] == 2


def test_complete_all_steps_completes_journey(auth_client, journey_service):
    journey = _create_journey(auth_client, journey_service).json()
    for step in journey["steps"]:
        resp = auth_client.patch(
            f"{JOURNEYS_URL}{journey['id']}/steps/{step['service_step']}/",
            {"status": "completed"},
            format="json",
        )
        assert resp.status_code == 200
    assert resp.json()["status"] == "completed"
    assert resp.json()["progress_percentage"] == 100


def test_skip_mandatory_step_rejected(auth_client, journey_service):
    journey = _create_journey(auth_client, journey_service).json()
    step_id = journey["steps"][0]["service_step"]
    resp = auth_client.patch(
        f"{JOURNEYS_URL}{journey['id']}/steps/{step_id}/",
        {"status": "skipped"},
        format="json",
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CANNOT_SKIP_MANDATORY_STEP"


def test_step_not_in_journey_404(auth_client, journey_service, service_factory):
    journey = _create_journey(auth_client, journey_service).json()
    other_service = service_factory()
    ServiceStep.objects.create(service=other_service, position=1, title="Other")
    foreign_step = ServiceStep.objects.get(service=other_service)
    resp = auth_client.patch(
        f"{JOURNEYS_URL}{journey['id']}/steps/{foreign_step.id}/",
        {"status": "completed"},
        format="json",
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "STEP_NOT_FOUND"


def test_cancel_journey(auth_client, journey_service):
    journey = _create_journey(auth_client, journey_service).json()
    resp = auth_client.post(f"{JOURNEYS_URL}{journey['id']}/cancel/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


def test_update_rejected_after_cancel(auth_client, journey_service):
    journey = _create_journey(auth_client, journey_service).json()
    auth_client.post(f"{JOURNEYS_URL}{journey['id']}/cancel/")
    step_id = journey["steps"][0]["service_step"]
    resp = auth_client.patch(
        f"{JOURNEYS_URL}{journey['id']}/steps/{step_id}/",
        {"status": "completed"},
        format="json",
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOURNEY_CLOSED"


def test_persistence_across_sessions(journey_service, citizen):
    """A journey survives logout/login and its next step is recalled."""
    session_1 = _client_for(citizen)
    journey = _create_journey(session_1, journey_service).json()
    step_id = journey["steps"][0]["service_step"]
    session_1.patch(
        f"{JOURNEYS_URL}{journey['id']}/steps/{step_id}/",
        {"status": "completed"},
        format="json",
    )

    # New client = new session (logged out)
    assert APIClient().get(f"{JOURNEYS_URL}{journey['id']}/").status_code == 401

    # Log back in
    session_2 = _client_for(citizen)
    resp = session_2.get(f"{JOURNEYS_URL}{journey['id']}/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["progress_percentage"] == 33
    assert body["current_step"]["position"] == 2
