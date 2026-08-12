"""Shared pytest fixtures."""

import uuid

import pytest
from django.contrib.auth import get_user_model
from govmate.agencies.models import GovernmentAgency
from govmate.services.models import Category, GovernmentService, RequiredDocumentType, ServiceStep

User = get_user_model()


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


@pytest.fixture
def category_factory():
    def _create(**kwargs):
        defaults = {"slug": _unique("category"), "name": _unique("Category")}
        defaults.update(kwargs)
        return Category.objects.create(**defaults)

    return _create


@pytest.fixture
def agency_factory():
    def _create(**kwargs):
        defaults = {"name": _unique("agency")}
        defaults.update(kwargs)
        agency = GovernmentAgency(**defaults)
        agency.save()
        return agency

    return _create


@pytest.fixture
def service_factory(agency_factory, category_factory):
    def _create(**kwargs):
        defaults = {
            "name": _unique("service"),
            "agency": agency_factory(),
            "category": category_factory(),
        }
        defaults.update(kwargs)
        service = GovernmentService(**defaults)
        service.save()
        return service

    return _create


@pytest.fixture
def step_factory(service_factory):
    def _create(service=None, position=1, **kwargs):
        defaults = {"title": _unique("Step"), "position": position}
        defaults.update(kwargs)
        return ServiceStep.objects.create(service=service or service_factory(), **defaults)

    return _create


@pytest.fixture
def doc_type_factory(service_factory):
    def _create(service=None, **kwargs):
        defaults = {"name": _unique("Document"), "accepted_file_types": "pdf,jpg"}
        defaults.update(kwargs)
        return RequiredDocumentType.objects.create(service=service or service_factory(), **defaults)

    return _create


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
def auth_client(citizen):
    """APIClient with a logged-in citizen via JWT."""

    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(citizen).access_token}")
    return client


@pytest.fixture
def auth_admin_client(admin_user):
    """APIClient with a logged-in content administrator via JWT."""

    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    client = APIClient()
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(admin_user).access_token}"
    )
    return client
