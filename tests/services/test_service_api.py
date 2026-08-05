"""Public service catalogue + categories API tests."""

import pytest

pytestmark = pytest.mark.django_db

LIST_URL = "/api/v1/services/"
CATEGORIES_URL = "/api/v1/services/categories/"


def test_anonymous_can_list_active_services(api_client, service_factory):
    service_factory(name="Passport application", slug="passport-application")
    service_factory(name="Birth certificate", slug="birth-certificate")
    service_factory(name="Hidden service", slug="inactive", is_active=False)
    resp = api_client.get(LIST_URL)
    assert resp.status_code == 200
    slugs = {item["slug"] for item in resp.json()["results"]}
    assert slugs == {"passport-application", "birth-certificate"}
    assert "inactive" not in slugs


def test_list_filter_by_category(api_client, category_factory, agency_factory, service_factory):
    business_cat = category_factory(slug="business", name="Business registration")
    service_factory(name="Passport application", slug="passport-application")
    service_factory(name="Business", slug="business-registration", category=business_cat)
    resp = api_client.get(LIST_URL, {"category": "business"})
    slugs = {item["slug"] for item in resp.json()["results"]}
    assert slugs == {"business-registration"}


def test_retrieve_by_slug_includes_steps_and_documents(
    api_client, service_factory, step_factory, doc_type_factory
):
    service = service_factory()
    step_factory(service=service, position=1, title="First step")
    doc_type_factory(service=service, name="Photo ID")
    resp = api_client.get(f"{LIST_URL}{service.slug}/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["slug"] == service.slug
    assert [s["title"] for s in body["steps"]] == ["First step"]
    assert [d["name"] for d in body["required_documents"]] == ["Photo ID"]
    assert body["agency"]["name"] == service.agency.name


def test_inactive_service_detail_returns_404(api_client, service_factory):
    service = service_factory(slug="inactive", is_active=False)
    assert api_client.get(f"{LIST_URL}{service.slug}/").status_code == 404


def test_categories_endpoint(api_client, category_factory):
    category_factory(slug="identity", name="Identity documents")
    category_factory(slug="business", name="Business registration")
    resp = api_client.get(CATEGORIES_URL)
    assert resp.status_code == 200
    slugs = {c["slug"] for c in resp.json()}
    assert slugs == {"identity", "business"}


def test_citizen_cannot_create_service(auth_client):
    assert auth_client.post(LIST_URL, {}, format="json").status_code == 405
