"""Phase 5 tests: citizen document uploads, submission, and review."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from govmate.documents.models import JourneyDocument
from govmate.documents.services import upload_journey_document
from govmate.journeys.models import CitizenJourney
from govmate.knowledge.storage import LocalStorageBackend
from govmate.services.models import ServiceStep

pytestmark = pytest.mark.django_db

DOCUMENTS_URL = "/api/v1/documents/"
ADMIN_DOCUMENTS_URL = "/api/v1/admin/documents/"


def _journey(service_factory, user_factory, **kwargs):
    service = service_factory()
    for i in range(1, 3):
        ServiceStep.objects.create(service=service, position=i, title=f"Step {i}")
    return CitizenJourney.objects.create(
        user=user_factory(email="owner@example.com"), service=service
    )


def _upload(client, journey, filename="grant-letter.pdf", content=b"PDF-BYTES-DATA"):
    upload = SimpleUploadedFile(filename, content, content_type="application/pdf")
    return client.post(
        DOCUMENTS_URL,
        {"journey": journey.id, "file": upload},
        format="multipart",
    )


# --------------------------------------------------------------------------- #
# Upload
# --------------------------------------------------------------------------- #


def test_upload_requires_auth(api_client, service_factory, user_factory):
    journey = _journey(service_factory, user_factory)
    resp = _upload(api_client, journey)
    assert resp.status_code == 401


def test_upload_to_own_journey_creates_document(
    auth_client, citizen, service_factory, user_factory
):
    journey = CitizenJourney.objects.create(
        user=citizen,
        service=service_factory(),
    )
    resp = _upload(auth_client, journey)
    assert resp.status_code == 201, resp.data
    body = resp.json()
    assert body["status"] == "uploaded"
    assert body["original_filename"] == "grant-letter.pdf"
    assert body["journey"] == journey.id
    assert len(body["checksum"]) == 64
    document = JourneyDocument.objects.get(id=body["id"])
    assert LocalStorageBackend().read_file(document.storage_key) == b"PDF-BYTES-DATA"
    assert journey.events.filter(event_type="document.uploaded").exists()


def test_upload_to_other_journey_404(auth_client, service_factory, user_factory):
    journey = _journey(service_factory, user_factory)
    resp = _upload(auth_client, journey)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_YOUR_JOURNEY"


def test_upload_with_unrelated_step_404(auth_client, citizen, service_factory):
    service = service_factory()
    foreign = service_factory()
    ServiceStep.objects.create(service=foreign, position=1, title="Foreign step")
    foreign_step = ServiceStep.objects.get(service=foreign)
    journey = CitizenJourney.objects.create(user=citizen, service=service)

    upload = SimpleUploadedFile("a.pdf", b"x", content_type="application/pdf")
    resp = auth_client.post(
        DOCUMENTS_URL,
        {"journey": journey.id, "step": foreign_step.id, "file": upload},
        format="multipart",
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "STEP_NOT_FOUND"


def test_upload_disallowed_extension_rejected(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    resp = _upload(auth_client, journey, filename="malware.exe", content=b"<script>")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_FILE_TYPE"
    assert JourneyDocument.objects.count() == 0


def test_upload_oversize_rejected(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    upload = SimpleUploadedFile("big.pdf", b"x" * 50, content_type="application/pdf")
    with override_settings(GOVMATE_MAX_DOCUMENT_BYTES=10):
        resp = auth_client.post(
            DOCUMENTS_URL,
            {"journey": journey.id, "file": upload},
            format="multipart",
        )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "DOCUMENT_TOO_LARGE"


def test_required_document_file_type_restriction(auth_client, citizen, service_factory):
    service = service_factory()
    doc_type = service.required_documents.create(name="Proof", accepted_file_types="pdf")
    journey = CitizenJourney.objects.create(user=citizen, service=service)

    png = SimpleUploadedFile("photo.png", b"PNG", content_type="image/png")
    resp = auth_client.post(
        DOCUMENTS_URL,
        {"journey": journey.id, "required_document": doc_type.id, "file": png},
        format="multipart",
    )
    assert resp.status_code == 422

    pdf = SimpleUploadedFile("letter.pdf", b"PDF", content_type="application/pdf")
    resp = auth_client.post(
        DOCUMENTS_URL,
        {"journey": journey.id, "required_document": doc_type.id, "file": pdf},
        format="multipart",
    )
    assert resp.status_code == 201, resp.data


# --------------------------------------------------------------------------- #
# Submit
# --------------------------------------------------------------------------- #


def test_submit_marks_under_review(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    doc = _upload(auth_client, journey).json()
    resp = auth_client.post(f"{DOCUMENTS_URL}{doc['id']}/submit/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "under_review"
    assert body["submitted_at"] is not None


def test_submit_other_users_document_404(auth_client, service_factory, user_factory):
    journey = _journey(service_factory, user_factory)
    upload = SimpleUploadedFile("a.pdf", b"x", content_type="application/pdf")
    document = upload_journey_document(journey.user, journey, upload)
    resp = auth_client.post(f"{DOCUMENTS_URL}{document.id}/submit/")
    assert resp.status_code == 404


def test_submit_twice_rejected(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    doc = _upload(auth_client, journey).json()
    auth_client.post(f"{DOCUMENTS_URL}{doc['id']}/submit/")
    resp = auth_client.post(f"{DOCUMENTS_URL}{doc['id']}/submit/")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "DOCUMENT_NOT_SUBMITTABLE"


# --------------------------------------------------------------------------- #
# Listing / ownership
# --------------------------------------------------------------------------- #


def test_list_returns_only_own_documents(auth_client, citizen, service_factory, user_factory):
    mine = CitizenJourney.objects.create(user=citizen, service=service_factory())
    _upload(auth_client, mine)

    other_journey = _journey(service_factory, user_factory)
    upload_journey_document(
        other_journey.user,
        other_journey,
        SimpleUploadedFile("other.pdf", b"o", content_type="application/pdf"),
    )

    resp = auth_client.get(DOCUMENTS_URL)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_retrieve_other_users_document_404(auth_client, service_factory, user_factory):
    journey = _journey(service_factory, user_factory)
    document = upload_journey_document(
        journey.user, journey, SimpleUploadedFile("a.pdf", b"x", content_type="application/pdf")
    )
    resp = auth_client.get(f"{DOCUMENTS_URL}{document.id}/")
    assert resp.status_code == 404


def test_list_filter_by_journey_and_status(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    _upload(auth_client, journey)
    resp = auth_client.get(DOCUMENTS_URL, {"journey": journey.id, "status": "uploaded"})
    assert len(resp.json()) == 1
    resp = auth_client.get(DOCUMENTS_URL, {"status": "approved"})
    assert resp.json() == []


# --------------------------------------------------------------------------- #
# File access
# --------------------------------------------------------------------------- #


def test_file_endpoint_streams_to_owner(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    doc = _upload(auth_client, journey, content=b"SECRET-PDF").json()
    resp = auth_client.get(f"{DOCUMENTS_URL}{doc['id']}/file/")
    assert resp.status_code == 200
    assert resp.content == b"SECRET-PDF"
    assert "grant-letter.pdf" in resp["Content-Disposition"]


def test_file_endpoint_denied_to_others(auth_client, service_factory, user_factory):
    journey = _journey(service_factory, user_factory)
    document = upload_journey_document(
        journey.user, journey, SimpleUploadedFile("a.pdf", b"x", content_type="application/pdf")
    )
    resp = auth_client.get(f"{DOCUMENTS_URL}{document.id}/file/")
    assert resp.status_code == 404


# --------------------------------------------------------------------------- #
# Admin review
# --------------------------------------------------------------------------- #


def _submitted_document(auth_client, citizen, service_factory):
    journey = CitizenJourney.objects.create(user=citizen, service=service_factory())
    doc = _upload(auth_client, journey).json()
    auth_client.post(f"{DOCUMENTS_URL}{doc['id']}/submit/")
    return JourneyDocument.objects.get(id=doc["id"])


def test_admin_approves_document(auth_admin_client, auth_client, citizen, service_factory):
    document = _submitted_document(auth_client, citizen, service_factory)
    resp = auth_admin_client.post(
        f"{ADMIN_DOCUMENTS_URL}{document.id}/review/",
        {"approved": True},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"
    document.refresh_from_db()
    assert document.reviewed_by is not None
    assert document.journey.events.filter(event_type="document.approved").exists()


def test_admin_rejects_document_with_notes(
    auth_admin_client, auth_client, citizen, service_factory
):
    document = _submitted_document(auth_client, citizen, service_factory)
    resp = auth_admin_client.post(
        f"{ADMIN_DOCUMENTS_URL}{document.id}/review/",
        {"approved": False, "notes": "legible scan required"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["review_notes"] == "legible scan required"


def test_review_requires_admin(auth_client, citizen, service_factory):
    document = _submitted_document(auth_client, citizen, service_factory)
    resp = auth_client.post(
        f"{ADMIN_DOCUMENTS_URL}{document.id}/review/",
        {"approved": True},
        format="json",
    )
    assert resp.status_code == 403


def test_admin_list_filters_by_status(auth_admin_client, auth_client, citizen, service_factory):
    _submitted_document(auth_client, citizen, service_factory)
    resp = auth_admin_client.get(ADMIN_DOCUMENTS_URL, {"status": "under_review"})
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    resp = auth_admin_client.get(ADMIN_DOCUMENTS_URL, {"status": "approved"})
    assert resp.json()["count"] == 0
