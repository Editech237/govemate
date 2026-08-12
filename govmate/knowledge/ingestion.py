"""Knowledge ingestion: extract, chunk, embed, review.

Only sources registered by an administrator are processed. Files are read from
storage (never stored in the database), URLs are fetched only when the admin
registered them as a source, and extracted text becomes reviewable chunks.
"""

from __future__ import annotations

import hashlib
import re
from html import unescape

from django.db import transaction
from django.utils import timezone

from govmate.core.exceptions import GovMateError

from .chunking import chunk_text
from .embeddings import get_embedding_backend
from .models import KnowledgeChunk, KnowledgeSource
from .storage import get_storage_backend

_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


def _strip_html(html: str) -> str:
    text = _SCRIPT_RE.sub(" ", html)
    text = _TAG_RE.sub(" ", text)
    return unescape(re.sub(r"\s+", " ", text)).strip()


def _extract_text(source: KnowledgeSource) -> str:
    if source.content_text:
        return source.content_text

    if source.s3_object_key:
        data = get_storage_backend().read_file(source.s3_object_key)
        if source.source_type == KnowledgeSource.SourceType.PDF_DOCUMENT:
            import io

            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n\n".join(pages)
        return data.decode("utf-8", errors="ignore")

    if source.official_source_url:
        import requests  # type: ignore[import-untyped]

        response = requests.get(source.official_source_url, timeout=20)
        response.raise_for_status()
        return _strip_html(response.text)

    return ""


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@transaction.atomic
def ingest_source(source_id: int, language: str | None = None) -> KnowledgeSource:
    """Extract text, split into chunks, embed them, and move to under_review."""
    source = KnowledgeSource.objects.select_for_update().get(pk=source_id)
    if language:
        source.language = language

    text = _extract_text(source)
    if not text.strip():
        source.ingestion_errors = "No extractable text."
        source.save(update_fields=["ingestion_errors", "updated_at"])
        raise GovMateError(
            "SOURCE_EMPTY",
            "No text could be extracted from this source.",
            status_code=422,
        )

    raw_chunks = chunk_text(text)
    if not raw_chunks:
        source.ingestion_errors = "No chunks produced."
        source.save(update_fields=["ingestion_errors", "updated_at"])
        raise GovMateError("SOURCE_EMPTY", "No chunks could be produced.", status_code=422)

    embeddings = get_embedding_backend().embed(raw_chunks)

    source.chunks.all().delete()
    for index, (content, vector) in enumerate(zip(raw_chunks, embeddings, strict=False)):
        KnowledgeChunk.objects.create(
            knowledge_source=source,
            content=content,
            chunk_position=index,
            embedding=vector,
            language=source.language,
            is_active=False,  # chunks become retrievable only after approval
        )

    source.checksum = _checksum(text)
    source.ingestion_errors = ""
    source.verification_status = KnowledgeSource.VerificationStatus.UNDER_REVIEW
    source.save(update_fields=["checksum", "ingestion_errors", "verification_status", "updated_at"])
    return source


@transaction.atomic
def review_source(
    source_id: int, approved: bool, notes: str = "", verified_by=None
) -> KnowledgeSource:
    """Approve or reject a source; approval activates its chunks."""
    source = KnowledgeSource.objects.select_for_update().get(pk=source_id)
    source.verification_status = (
        KnowledgeSource.VerificationStatus.APPROVED
        if approved
        else KnowledgeSource.VerificationStatus.REJECTED
    )
    source.last_verified_at = timezone.now()
    source.verified_by = verified_by
    source.ingestion_errors = notes
    source.chunks.update(is_active=approved)
    source.save(
        update_fields=[
            "verification_status",
            "last_verified_at",
            "verified_by",
            "ingestion_errors",
            "updated_at",
        ]
    )
    return source


def activate_source(source_id: int, verified_by=None) -> KnowledgeSource:
    """Re-activate a previously approved source after edits."""
    return review_source(source_id, approved=True, verified_by=verified_by)
