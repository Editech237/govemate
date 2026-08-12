"""Citizen document workflow: upload, submit, review.

Files are stored via the Phase 4 storage backend (local disk or S3) and only
metadata plus the object key live in CockroachDB. Every mutation is audited on
the owning journey.
"""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from govmate.core.exceptions import GovMateError
from govmate.journeys.models import CitizenJourney, JourneyEvent
from govmate.knowledge.storage import get_storage_backend
from govmate.services.models import RequiredDocumentType, ServiceStep

from .models import JourneyDocument

_REVIEWABLE = {JourneyDocument.Status.UPLOADED, JourneyDocument.Status.REJECTED}


def _audit(journey: CitizenJourney, event_type: str, detail: str = "") -> None:
    JourneyEvent.objects.create(journey=journey, event_type=event_type, detail=detail)


def _validate_targets(user, journey: CitizenJourney, step_id, required_document_id):
    """Check step / required-document belong to the journey's service, and
    return the resolved objects (or None) for use during upload."""
    if journey.user_id != user.id:
        raise GovMateError(
            "NOT_YOUR_JOURNEY",
            "You can only attach documents to your own journey.",
            status_code=404,
        )

    step = None
    if step_id:
        step = ServiceStep.objects.filter(pk=step_id, service_id=journey.service_id).first()
        if step is None:
            raise GovMateError(
                "STEP_NOT_FOUND",
                "The requested step does not belong to this journey's service.",
                status_code=404,
            )

    required_document = None
    if required_document_id:
        required_document = RequiredDocumentType.objects.filter(pk=required_document_id).first()
        if required_document is None or required_document.service_id != journey.service_id:
            raise GovMateError(
                "REQUIRED_DOCUMENT_NOT_FOUND",
                "The requested document type does not belong to this journey's service.",
                status_code=404,
            )
    return step, required_document


def _allowed_extensions(required_document: RequiredDocumentType | None) -> set[str]:
    if required_document and required_document.accepted_file_types.strip():
        return {
            ext.strip().lstrip(".").lower()
            for ext in required_document.accepted_file_types.split(",")
            if ext.strip()
        }
    return set(settings.GOVMATE_ALLOWED_DOCUMENT_EXTENSIONS)


def _validate_file(file, required_document: RequiredDocumentType | None) -> None:
    if file.size > settings.GOVMATE_MAX_DOCUMENT_BYTES:
        raise GovMateError(
            "DOCUMENT_TOO_LARGE",
            f"Files must be at most {settings.GOVMATE_MAX_DOCUMENT_BYTES} bytes.",
            status_code=413,
        )

    ext = Path(file.name).suffix.lower().lstrip(".")
    allowed = _allowed_extensions(required_document)
    if allowed and ext not in allowed:
        raise GovMateError(
            "INVALID_FILE_TYPE",
            f"Unsupported file type '{file.name}'. Allowed: {', '.join(sorted(allowed))}.",
            status_code=422,
        )


def _checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@transaction.atomic
def upload_journey_document(
    user,
    journey: CitizenJourney,
    file,
    step_id=None,
    required_document_id=None,
) -> JourneyDocument:
    """Store a citizen file, validate targets and type, and audit the upload."""
    step, required_document = _validate_targets(user, journey, step_id, required_document_id)
    _validate_file(file, required_document)

    data = file.read()
    ext = Path(file.name).suffix.lower() or ".bin"
    storage_key = f"journeys/journey-{journey.id}/{uuid.uuid4()}{ext}"
    get_storage_backend().save_file(storage_key, data)

    document = JourneyDocument.objects.create(
        journey=journey,
        step=step,
        required_document=required_document,
        owner=user,
        original_filename=file.name,
        storage_key=storage_key,
        file_size_bytes=file.size,
        content_type=file.content_type or "",
        checksum=_checksum(data),
    )
    _audit(journey, "document.uploaded", detail=f"document={document.id}")
    return document


@transaction.atomic
def submit_document(user, document_id: int) -> JourneyDocument:
    """Mark a citizen-owned document as ready for administrator review."""
    document = JourneyDocument.objects.select_for_update().get(pk=document_id)
    if document.owner_id != user.id:
        raise GovMateError("DOCUMENT_NOT_FOUND", "Document not found.", status_code=404)
    if document.status not in _REVIEWABLE:
        raise GovMateError(
            "DOCUMENT_NOT_SUBMITTABLE",
            f"A {document.status} document cannot be submitted.",
            status_code=409,
        )
    document.status = JourneyDocument.Status.UNDER_REVIEW
    document.submitted_at = timezone.now()
    document.save(update_fields=["status", "submitted_at", "updated_at"])
    _audit(document.journey, "document.submitted", detail=f"document={document.id}")
    return document


@transaction.atomic
def review_document(reviewer, document_id: int, approved: bool, notes: str = "") -> JourneyDocument:
    """Approve or reject a submitted document on behalf of the content office."""
    document = JourneyDocument.objects.select_for_update().get(pk=document_id)
    document.status = (
        JourneyDocument.Status.APPROVED if approved else JourneyDocument.Status.REJECTED
    )
    document.review_notes = notes
    document.reviewed_by = reviewer
    document.reviewed_at = timezone.now()
    document.save(
        update_fields=[
            "status",
            "review_notes",
            "reviewed_by",
            "reviewed_at",
            "updated_at",
        ]
    )
    event_type = "document.approved" if approved else "document.rejected"
    _audit(document.journey, event_type, detail=f"document={document.id}")
    return document


def read_file_bytes(document: JourneyDocument) -> bytes:
    return get_storage_backend().read_file(document.storage_key)
