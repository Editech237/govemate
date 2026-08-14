"""Assistant pipeline: retrieve grounded context and generate an answer.

``ask_question`` is the entry point used by the API. It delegates to the agent
orchestrator in ``govmate.assistant.agent`` which plans and executes tool calls,
recalls memory, persists the turn as user/assistant/tool messages, records an
``AgentRun`` with usage telemetry, and stores first-class ``AnswerCitation``
rows for every cited source.
"""

from __future__ import annotations

from govmate.assistant.models import Conversation, ConversationMessage
from govmate.core.exceptions import GovMateError

from .agent import run_agent_turn


def ask_question(
    user,
    conversation: Conversation,
    question: str,
    *,
    journey_id: int | None = None,
    top_k: int | None = None,
) -> ConversationMessage:
    """Run one grounded agent turn; returns the persisted assistant message."""
    if conversation.user_id != user.id:
        raise GovMateError("CONVERSATION_NOT_FOUND", "Conversation not found.", status_code=404)
    return run_agent_turn(
        user,
        conversation,
        question,
        journey_id=journey_id,
        top_k=top_k,
    )
