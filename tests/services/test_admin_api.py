"""Admin CRUD permission tests for the government service domain."""

import pytest

pytestmark = pytest.mark.django_db

ADMIN_SERVICES_URL = "/api/v1/admin/services/"
ADMIN_AGENCIES_URL = "/api/v1/admin/agencies/"
ADMIN_STEPS_URL = "/api/v1/admin/steps/"
ADMIN_DOCS_URL = "/api/v1/admin/required-documents/"
ADMIN_CATEGORIES_URL = "/api/v1/admin/categories/"


def test_anonymous_admin_create_forbidden(api_client):
    assert api_client.post(ADMIN_SERVICES_URL, {}, format="json").status_code == 401


def test_citizen_admin_create_forbidden(auth_client):
    assert auth_client.post(ADMIN_SERVICES_URL, {}, format="json").status_code == 403


def test_admin_can_create_service(auth_admin_client, agency_factory, category_factory):
    agency = agency_factory()
    category = category_factory()
    resp = auth_admin_client.post(
        ADMIN_SERVICES_URL,
        {
            "name": "New service",
            "slug": "new-service",
            "agency": agency.id,
            "category": category.id,
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.json()["name"] == "New service"


def test_admin_can_update_service(auth_admin_client, service_factory):
    service = service_factory()
    resp = auth_admin_client.patch(
        f"{ADMIN_SERVICES_URL}{service.slug}/",
        {"short_description": "Updated description"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.json()["short_description"] == "Updated description"


def test_admin_can_create_step(auth_admin_client, service_factory):
    service = service_factory()
    resp = auth_admin_client.post(
        ADMIN_STEPS_URL,
        {"service": service.id, "position": 1, "title": "New step"},
        format="json",
    )
    assert resp.status_code == 201


def test_admin_can_create_required_document(auth_admin_client, service_factory):
    service = service_factory()
    resp = auth_admin_client.post(
        ADMIN_DOCS_URL,
        {"service": service.id, "name": "National ID", "accepted_file_types": "pdf"},
        format="json",
    )
    assert resp.status_code == 201


def test_admin_can_crud_agencies(auth_admin_client):
    resp = auth_admin_client.post(ADMIN_AGENCIES_URL, {"name": "New Agency"}, format="json")
    assert resp.status_code == 201
    agency_id = resp.json()["id"]
    assert auth_admin_client.get(f"{ADMIN_AGENCIES_URL}{agency_id}/").status_code == 200
    assert auth_admin_client.delete(f"{ADMIN_AGENCIES_URL}{agency_id}/").status_code == 204


def test_admin_can_crud_categories(auth_admin_client):
    resp = auth_admin_client.post(
        ADMIN_CATEGORIES_URL,
        {"slug": "education", "name": "Education"},
        format="json",
    )
    assert resp.status_code == 201


def test_citizen_cannot_list_admin_namespace(auth_client):
    assert auth_client.get(ADMIN_SERVICES_URL).status_code == 403
