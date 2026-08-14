"""Phase 6 tests: the grounded caseworker assistant (template generator)."""

import pytest
from govmate.assistant.generators import NO_KNOWLEDGE_MESSAGE, TemplateGenerator
from govmate.assistant.models import Conversation
from govmate.knowledge.ingestion import ingest_source, review_source
from govmate.knowledge.models import KnowledgeSource
from govmate.services.models import ServiceStep

pytestmark = pytest.mark.django_db

CONVERSATIONS_URL = "/api/v1/conversations/"


def _approved_source(service):
    source = KnowledgeSource.objects.create(
        agency=service.agency,
        service=service,
        title="Passport procedure guide",
        content_text=(
            "Applying for a passport requires gathering the required documents "
            "listed in the procedure steps before attending an appointment."
        ),
        source_type=KnowledgeSource.SourceType.PLAIN_TEXT,
    )
    ingest_source(source.id)
    review_source(source.id, approved=True)
    source.refresh_from_db()
    return source


def _journey(citizen, service, completed_steps=0):
    from govmate.journeys.services import create_journey

    journey = create_journey(citizen, service)
    steps = list(ServiceStep.objects.filter(service=service).order_by("position"))
    for step in steps[:completed_steps]:
        from govmate.journeys.models import JourneyStepProgress
        from govmate.journeys.services import update_step_status

        progress = JourneyStepProgress.objects.get(journey=journey, service_step=step)
        if progress.status == JourneyStepProgress.Status.COMPLETED:
            continue
        journey = update_step_status(journey, step, "completed")
    journey.refresh_from_db()
    return journey


def _create_conversation(client, **payload):
    return client.post(CONVERSATIONS_URL, payload or {"title": "passport"}, format="json")


def _ask(client, conversation_id, question, **payload):
    data = {"question": question, **payload}
    return client.post(f"{CONVERSATIONS_URL}{conversation_id}/ask/", data, format="json")


# --------------------------------------------------------------------------- #
# Generator behaviour
# --------------------------------------------------------------------------- #


def test_template_generator_deterministic_and_grounded():
    chunks = [
        {
            "content": "Passport applications require photo identification.",
            "relevance": 0.9,
            "source": {
                "title": "Passport guide",
                "official_source_url": "https://example.gov/guide",
                "agency": "Passport Office",
                "is_demo_data": False,
            },
        }
    ]
    gen = TemplateGenerator()
    first = gen.generate("what documents do I need?", chunks, None)
    second = gen.generate("what documents do I need?", chunks, None)
    assert first == second
    assert "Based on the information we have" in first["content"]
    assert first["citations"][0]["title"] == "Passport guide"
    assert first["citations"][0]["official_source_url"] == "https://example.gov/guide"
    assert "[1] Passport guide" in first["content"]


def test_template_generator_no_chunks_fallback():
    gen = TemplateGenerator()
    result = gen.generate("unknown question", [], None)
    assert NO_KNOWLEDGE_MESSAGE in result["content"]
    assert result["citations"] == []


def test_template_generator_journey_advice():
    chunks = [
        {
            "content": "A paragraph of helpful knowledge.",
            "relevance": 0.8,
            "source": {
                "title": "Guide",
                "official_source_url": "",
                "agency": "A",
                "is_demo_data": True,
            },
        }
    ]

    class FakeJourney:
        progress_percentage = 50
        current_step = type("Step", (), {"title": "Submit documents"})()
        service = type(
            "Service",
            (),
            {
                "required_documents": type(
                    "QS",
                    (),
                    {"values_list": lambda *a, **k: ["ID proof", "Photo"]},
                )()
            },
        )()

    result = TemplateGenerator().generate("next step?", chunks, FakeJourney())
    assert "50% complete" in result["content"]
    assert "Submit documents" in result["content"]
    assert "Typical documents: ID proof, Photo" in result["content"]


# --------------------------------------------------------------------------- #
# ask pipeline
# --------------------------------------------------------------------------- #


def test_ask_persists_messages_and_citations(auth_client, citizen, service_factory):
    service = service_factory()
    for i in range(1, 3):
        ServiceStep.objects.create(service=service, position=i, title=f"Step {i}")
    _approved_source(service)

    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "what documents do I need for a passport?")
    assert resp.status_code == 200, resp.data
    body = resp.json()
    assert body["role"] == "assistant"
    assert "DEMO AI response" in body["content"]
    assert len(body["citations"]) >= 1

    conversation = Conversation.objects.get(id=conv["id"])
    roles = {msg.role for msg in conversation.messages.all()}
    assert {"user", "assistant", "tool"} <= roles
    user_msg = conversation.messages.filter(role="user").first()
    assistant_msg = conversation.messages.filter(role="assistant").first()
    assert user_msg is not None and user_msg.role == "user"
    assert assistant_msg is not None and assistant_msg.role == "assistant"


def test_ask_requires_auth(api_client):
    resp = api_client.post(f"{CONVERSATIONS_URL}1/ask/", {"question": "hi"}, format="json")
    assert resp.status_code == 401


def test_ask_anchors_journey_context(auth_client, citizen, service_factory):
    service = service_factory()
    for i in range(1, 3):
        ServiceStep.objects.create(service=service, position=i, title=f"Step {i}")
    journey = _journey(citizen, service, completed_steps=1)
    _approved_source(service)

    assert journey.progress_percentage == 50
    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "what should I do next?", journey=journey.id)
    assert resp.status_code == 200
    assert "50% complete" in resp.json()["content"]
    conversation = Conversation.objects.get(id=conv["id"])
    assert conversation.journey_id == journey.id


def test_ask_with_other_users_journey_404(auth_client, service_factory, user_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    other = user_factory(email="other@example.com")
    other_journey = _journey(other, service)

    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "hello", journey=other_journey.id)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "JOURNEY_NOT_FOUND"


def test_ask_fallback_when_no_knowledge(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "completely unrelated query")
    assert resp.status_code == 200
    assert "don't have information" in resp.json()["content"]
    assert resp.json()["citations"] == []


# --------------------------------------------------------------------------- #
# Conversation ownership
# --------------------------------------------------------------------------- #


def test_list_only_own_conversations(auth_client, user_factory, api_client):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    _create_conversation(auth_client)
    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    _create_conversation(other_client)

    resp = auth_client.get(CONVERSATIONS_URL)
    assert resp.status_code == 200
    assert resp.json()["count"] == 1


def test_retrieve_other_users_conversation_404(auth_client, service_factory, user_factory):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    conv = _create_conversation(other_client).json()
    assert auth_client.get(f"{CONVERSATIONS_URL}{conv['id']}/").status_code == 404


def test_ask_other_users_conversation_404(auth_client, service_factory, user_factory):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    conv = _create_conversation(other_client).json()
    resp = _ask(auth_client, conv["id"], "hi")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_create_conversation_invalid_language_rejected(auth_client):
    resp = _create_conversation(auth_client, language="zz")
    assert resp.status_code == 400
