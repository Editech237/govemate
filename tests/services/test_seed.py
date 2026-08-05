"""Seed-command tests."""

from io import StringIO

import pytest
from django.core.management import call_command
from govmate.agencies.models import GovernmentAgency
from govmate.services.models import (
    Category,
    GovernmentService,
    RequiredDocumentType,
    ServiceStep,
)

pytestmark = pytest.mark.django_db


def test_seed_creates_demo_services():
    call_command("seed_demo_services", stdout=StringIO())
    assert Category.objects.count() == 3
    assert GovernmentAgency.objects.count() == 3
    assert GovernmentService.objects.count() == 3
    assert ServiceStep.objects.count() >= 15
    assert RequiredDocumentType.objects.count() >= 6


def test_seed_is_idempotent():
    call_command("seed_demo_services", stdout=StringIO())
    call_command("seed_demo_services", stdout=StringIO())
    assert GovernmentService.objects.count() == 3


def test_seed_marks_demo_data():
    call_command("seed_demo_services", stdout=StringIO())
    service = GovernmentService.objects.get(slug="passport-application")
    assert service.is_demo_data is True
    assert service.agency.is_demo_data is True
