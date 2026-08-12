"""Phase 4 tests: fields, chunking, embeddings, ingestion, retrieval, API."""

import pytest
from govmate.knowledge.chunking import chunk_text
from govmate.knowledge.embeddings import HashEmbeddingBackend
from govmate.knowledge.fields import VectorField, _format_vector, _parse_vector
from govmate.knowledge.ingestion import ingest_source, review_source
from govmate.knowledge.models import KnowledgeChunk, KnowledgeSource
from govmate.knowledge.retrieval import search_knowledge
from govmate.knowledge.storage import LocalStorageBackend, get_storage_backend

pytestmark = pytest.mark.django_db

DEMO_CONTENT = "\n\n".join(
    [
        "Applying for a passport requires gathering the required documents "
        "listed in the procedure steps.",
        "The application form and photo identification are among the documents "
        "you must prepare before attending an appointment.",
        "After submission you may be asked to pay a fee and wait for the "
        "passport to be processed before collection.",
    ]
)


def _create_source(service_factory, **kwargs):
    defaults = {
        "title": "Passport procedure guide",
        "content_text": DEMO_CONTENT,
        "source_type": KnowledgeSource.SourceType.PLAIN_TEXT,
    }
    defaults.update(kwargs)
    if "service" not in defaults and "agency" not in defaults:
        service = service_factory()
        defaults["service"] = service
        defaults["agency"] = service.agency
    return KnowledgeSource.objects.create(**defaults)


def _approved_source(service_factory):
    source = _create_source(service_factory)
    ingest_source(source.id)
    review_source(source.id, approved=True)
    source.refresh_from_db()
    return source


# --------------------------------------------------------------------------- #
# VectorField
# --------------------------------------------------------------------------- #


def test_vector_field_round_trip():
    field = VectorField(dim=4)
    assert field.db_type(None) == "vector(4)"
    vector = [0.1, 0.2, 0.3, 0.4]
    formatted = field.get_prep_value(vector)
    assert formatted.startswith("[") and formatted.endswith("]")
    assert field.to_python(formatted) == vector
    assert field.from_db_value(formatted, None, None) == vector


def test_vector_field_none():
    field = VectorField(dim=4)
    assert field.get_prep_value(None) is None
    assert field.from_db_value(None, None, None) is None


def test_vector_format_helpers():
    assert _parse_vector(_format_vector([1.5, -2.0, 3.25])) == [1.5, -2.0, 3.25]


def test_embedding_stored_and_retrieved(service_factory):
    source = _approved_source(service_factory)
    chunk = KnowledgeChunk.objects.get(knowledge_source=source, chunk_position=0)
    assert chunk.embedding is not None
    assert len(chunk.embedding) > 0
    stored = KnowledgeChunk.objects.get(pk=chunk.pk).embedding
    assert stored == pytest.approx(chunk.embedding, abs=1e-6)


# --------------------------------------------------------------------------- #
# Chunking
# --------------------------------------------------------------------------- #


def test_chunk_text_paragraph_alignment():
    chunks = chunk_text(DEMO_CONTENT, target_chars=160)
    assert len(chunks) >= 2
    for chunk in chunks:
        assert "\n\n" not in chunk  # paragraphs are never split


def test_chunk_text_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []


def test_chunk_text_single_short_paragraph():
    assert chunk_text("One short paragraph.", target_chars=400) == ["One short paragraph."]


# --------------------------------------------------------------------------- #
# Embeddings
# --------------------------------------------------------------------------- #


def test_hash_embedding_deterministic_and_normalized():
    backend = HashEmbeddingBackend(dim=64)
    v1 = backend.embed(["passport application"])[0]
    v2 = backend.embed(["passport application"])[0]
    assert v1 == v2
    norm = sum(x * x for x in v1) ** 0.5
    assert norm == pytest.approx(1.0, abs=1e-6)
    assert len(v1) == 64


def test_hash_embedding_semantic_ordering():
    backend = HashEmbeddingBackend(dim=1024)

    def cos(a, b):
        dot = sum(x * y for x, y in zip(a, b, strict=False))
        return dot

    passport_q = backend.embed(["passport application documents"])[0]
    business_q = backend.embed(["business registration documents"])[0]
    assert cos(passport_q, passport_q) > cos(passport_q, business_q)


# --------------------------------------------------------------------------- #
# Ingestion & approval
# --------------------------------------------------------------------------- #


def test_ingest_moves_source_to_under_review_and_creates_chunks(service_factory):
    source = _create_source(service_factory)
    ingest_source(source.id)
    source.refresh_from_db()
    assert source.verification_status == KnowledgeSource.VerificationStatus.UNDER_REVIEW
    assert source.chunks.count() >= 1
    assert source.chunks.filter(is_active=False).count() == source.chunks.count()


def test_review_approval_activates_chunks(service_factory):
    source = _create_source(service_factory)
    ingest_source(source.id)
    review_source(source.id, approved=True)
    source.refresh_from_db()
    assert source.verification_status == KnowledgeSource.VerificationStatus.APPROVED
    assert source.chunks.filter(is_active=True).count() == source.chunks.count()


def test_review_rejection_keeps_chunks_inactive(service_factory):
    source = _create_source(service_factory)
    ingest_source(source.id)
    review_source(source.id, approved=False, notes="outdated")
    source.refresh_from_db()
    assert source.verification_status == KnowledgeSource.VerificationStatus.REJECTED
    assert source.ingestion_errors == "outdated"
    assert source.chunks.filter(is_active=True).count() == 0


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #


def test_search_returns_approved_chunks_with_citations(service_factory):
    _approved_source(service_factory)
    results = search_knowledge("how do I apply for a passport", limit=3)
    assert results
    assert (
        "passport" in results[0]["content"].lower()
        or "passport" in results[0]["source"]["title"].lower()
    )
    first = results[0]
    assert {"chunk_id", "content", "relevance", "source"}.issubset(first)
    assert first["source"]["is_demo_data"] is False
    assert first["source"]["title"] == "Passport procedure guide"


def test_search_ignores_rejected_and_inactive_sources(service_factory):
    source = _create_source(service_factory)
    ingest_source(source.id)
    review_source(source.id, approved=False)
    assert search_knowledge("passport") == []

    source2 = _approved_source(service_factory)
    source2.is_active = False
    source2.save(update_fields=["is_active"])
    assert search_knowledge("passport") == []


def test_search_ignores_unapproved_chunks_even_if_source_approved(service_factory):
    source = _approved_source(service_factory)
    # Simulate an edited chunk that was never re-approved.
    chunk = source.chunks.first()
    chunk.is_active = False
    chunk.save(update_fields=["is_active"])
    assert search_knowledge("passport") == []


def test_search_service_filter(service_factory):
    source = _approved_source(service_factory)
    results = search_knowledge("passport", service=source.service.slug)
    assert results
    other = search_knowledge("passport", service="another-service")
    assert other == []


def test_search_empty_query_returns_nothing(service_factory):
    _approved_source(service_factory)
    assert search_knowledge("   ") == []


# --------------------------------------------------------------------------- #
# Storage backend
# --------------------------------------------------------------------------- #


def test_local_storage_round_trip(tmp_path):
    backend = LocalStorageBackend(root=tmp_path)
    key = backend.save_file("docs/test.txt", b"hello")
    assert backend.read_file(key) == b"hello"
    assert backend.presigned_url(key).startswith("/storage/")


def test_get_storage_backend_defaults_to_local():
    assert isinstance(get_storage_backend(), LocalStorageBackend)


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #


def test_search_api_allows_anonymous(api_client, service_factory):
    _approved_source(service_factory)
    resp = api_client.post(
        "/api/v1/knowledge/search/",
        {"query": "passport application"},
        format="json",
    )
    assert resp.status_code == 200
    assert len(resp.json()["results"]) >= 1


def test_search_api_validates_query(api_client):
    resp = api_client.post("/api/v1/knowledge/search/", {"query": ""}, format="json")
    assert resp.status_code == 400


def test_admin_source_create_requires_admin(api_client, service_factory):
    service = service_factory()
    resp = api_client.post(
        "/api/v1/admin/knowledge/",
        {"title": "New guide", "agency": service.agency.id, "service": service.id},
        format="json",
    )
    assert resp.status_code == 401


def test_admin_source_create_rejected_for_citizen(auth_client, service_factory):
    service = service_factory()
    resp = auth_client.post(
        "/api/v1/admin/knowledge/",
        {"title": "New guide", "agency": service.agency.id, "service": service.id},
        format="json",
    )
    assert resp.status_code == 403


def test_admin_source_create_and_ingest_and_review(auth_admin_client, service_factory):
    service = service_factory()
    created = auth_admin_client.post(
        "/api/v1/admin/knowledge/",
        {
            "title": "New passport guide",
            "agency": service.agency.id,
            "service": service.id,
            "content_text": DEMO_CONTENT,
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    source_id = created.json()["id"]

    ingested = auth_admin_client.post(f"/api/v1/admin/knowledge/{source_id}/ingest/")
    assert ingested.status_code == 200, ingested.data
    assert ingested.json()["verification_status"] == "under_review"
    assert ingested.json()["ingestion_errors"] == ""

    approved = auth_admin_client.post(
        f"/api/v1/admin/knowledge/{source_id}/review/",
        {"approved": True},
        format="json",
    )
    assert approved.status_code == 200
    assert approved.json()["verification_status"] == "approved"

    chunks = auth_admin_client.get(f"/api/v1/admin/knowledge/{source_id}/chunks/")
    assert chunks.status_code == 200
    assert len(chunks.json()) >= 1


def test_admin_chunks_endpoint_requires_admin(api_client, service_factory):
    source = _approved_source(service_factory)
    resp = api_client.get(f"/api/v1/admin/knowledge/{source.id}/chunks/")
    assert resp.status_code == 401
