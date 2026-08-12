"""Assistant pipeline: retrieve grounded context and generate an answer.

Answers are grounded in approved knowledge chunks (Phase 4) and the citizen's
journey state (Phase 3/5). Every turn is persisted as user/assistant messages
with citation metadata.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction

from govmate.core.exceptions import GovMateError
from govmate.journeys.models import CitizenJourney
from govmate.knowledge.retrieval import search_knowledge

from .generators import get_generator
from .models import Conversation, ConversationMessage


def _journey_context(user, journey_id) -> CitizenJourney | None:
    if not journey_id:
        return None
    journey = (
        CitizenJourney.objects.filter(pk=journey_id, user=user)
        .select_related("service", "current_step")
        .prefetch_related("service__required_documents")
        .first()
    )
    if journey is None:
        raise GovMateError(
            "JOURNEY_NOT_FOUND",
            "The requested journey does not belong to you.",
            status_code=404,
        )
    return journey


def _build_citations(messages: list[ConversationMessage]) -> list[dict[str, Any]]:
    """Aggregate a stable citation list from the previous assistant turn."""
    for msg in reversed(messages):
        if msg.role == ConversationMessage.Role.ASSISTANT and msg.citations:
            return list(msg.citations)
    return []


@transaction.atomic
def ask_question(
    user,
    conversation: Conversation,
    question: str,
    *,
    journey_id: int | None = None,
    top_k: int | None = None,
) -> ConversationMessage:
    """Run one grounded turn: retrieve, generate, persist user + assistant."""
    if conversation.user_id != user.id:
        raise GovMateError("CONVERSATION_NOT_FOUND", "Conversation not found.", status_code=404)

    journey = _journey_context(user, journey_id) if journey_id else conversation.journey

    if journey is not None:
        conversation.journey = journey
        conversation.save(update_fields=["journey", "updated_at"])
        service_slug = journey.service.slug
    else:
        service_slug = None

    conversation.language = conversation.language or settings.GOVMATE_DEFAULT_LANGUAGE
    chunks = search_knowledge(
        question,
        language=conversation.language,
        service=service_slug,
        limit=top_k or settings.GOVMATE_SEARCH_TOP_K,
    )

    previous = list(conversation.messages.order_by("created_at"))
    history = _build_citations(previous)
    metadata = {"history_citations": history}

    ConversationMessage.objects.create(
        conversation=conversation,
        role=ConversationMessage.Role.USER,
        content=question,
        metadata={"journey": journey.id if journey else None},
    )

    generated = get_generator().generate(question, chunks, journey)
    assistant_message = ConversationMessage.objects.create(
        conversation=conversation,
        role=ConversationMessage.Role.ASSISTANT,
        content=generated["content"],
        citations=generated["citations"],
        metadata=metadata,
    )
    if not conversation.title:
        conversation.title = question[:80]
        conversation.save(update_fields=["title", "updated_at"])
    return assistant_message
