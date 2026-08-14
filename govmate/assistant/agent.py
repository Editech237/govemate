"""Agent orchestration for the GovMate caseworker.

A single grounded turn is planned, executed, and recorded:

1. An ``AgentRun`` is created to make the turn observable (tokens, duration,
   status, tool calls).
2. A deterministic tool plan is derived from the citizen's question and their
   journey state (knowledge grounding, memory recall, journey/document/source
   tools as relevant).
3. Tool calls are executed and each invocation is persisted as a ``tool``
   conversation message with its result.
4. The generator receives the retrieved chunks plus the tool context and
   produces a grounded answer.
5. The user and assistant messages are persisted, and every citation is stored
   as a first-class ``AnswerCitation`` row.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from govmate.core.exceptions import GovMateError
from govmate.journeys.models import CitizenJourney

from .generators import get_generator
from .models import AgentRun, AnswerCitation, Conversation, ConversationMessage
from .tools import invoke_tool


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


def _plan_tools(question: str, conversation: Conversation, journey) -> list[str]:
    """Deterministic tool plan derived from question intent and journey state."""
    q = question.lower()
    tools: list[str] = ["search_government_knowledge", "recall_user_memory"]

    if any(
        token in q
        for token in [
            "journey",
            "progress",
            "next step",
            "status",
            "checklist",
            "how far",
            "where am i",
        ]
    ):
        tools.append("get_active_journeys")
        if journey is not None:
            tools.append("get_journey_progress")

    if any(token in q for token in ["apply", "start a", "begin", "new journey", "how do i"]):
        tools.append("find_relevant_service")

    if journey is not None and any(
        token in q for token in ["document", "upload", "attach", "submit file"]
    ):
        tools.append("prepare_document_upload")

    if any(token in q for token in ["remember", "my name is", "i am a", "i prefer", "call me"]):
        tools.append("save_user_memory")

    if any(token in q for token in ["source", "citation", "reference", "where did you"]):
        tools.append("list_answer_sources")

    seen: set[str] = set()
    ordered: list[str] = []
    for tool in tools:
        if tool not in seen:
            seen.add(tool)
            ordered.append(tool)
    return ordered


_MEMORY_PATTERNS = [
    re.compile(r"\bremember\s+my\s+(?P<key>[a-z ]+?)\s+is\s+(?P<value>.+)$", re.IGNORECASE),
    re.compile(r"\bmy\s+name\s+is\s+(?P<value>[A-Za-zÀ-ÿ \-']+)$", re.IGNORECASE),
    re.compile(r"\bi\s+live\s+in\s+(?P<value>[A-Za-zÀ-ÿ \-']+)$", re.IGNORECASE),
    re.compile(r"\bi\s+prefer\s+(?P<value>.+)$", re.IGNORECASE),
]


def _parse_memory_arguments(question: str) -> dict[str, Any]:
    """Best-effort extraction of a memory fact from a question sentence."""
    stripped = question.strip()
    for pattern in _MEMORY_PATTERNS:
        match = pattern.search(stripped)
        if not match:
            continue
        value = match.group("value").strip()
        if not value:
            continue
        if "key" in match.groupdict():
            key = re.sub(r"\s+", "_", match.group("key").strip()).strip("_")
            key = key or "fact"
            memory_type = "preference" if "prefer" in question.lower() else "context"
        else:
            lowered = question.lower()
            if "name" in lowered:
                key = "name"
            elif "live" in lowered:
                key = "location"
            else:
                key = "preference"
            memory_type = "context" if key in {"name", "location"} else "preference"
        return {"key": key, "value": value, "memory_type": memory_type}
    return {"key": "fact", "value": stripped, "memory_type": "other"}


def _resolve_tool_args(tool_name, question, user, conversation, journey, top_k) -> dict[str, Any]:
    if tool_name == "search_government_knowledge":
        service_slug = journey.service.slug if journey is not None else None
        return {
            "query": question,
            "language": conversation.language or settings.GOVMATE_DEFAULT_LANGUAGE,
            "service": service_slug,
            "limit": top_k,
        }
    if tool_name == "recall_user_memory":
        return {}
    if tool_name == "get_active_journeys":
        return {}
    if tool_name == "get_journey_progress":
        return {"journey_id": journey.id}
    if tool_name == "find_relevant_service":
        return {"query": question}
    if tool_name == "prepare_document_upload":
        return {"journey_id": journey.id}
    if tool_name == "save_user_memory":
        return _parse_memory_arguments(question)
    if tool_name == "list_answer_sources":
        return {"conversation_id": conversation.id}
    return {}


def _compact_tool_context(tool_name: str, result: dict[str, Any]) -> str:
    """Reduce a tool result to a compact, generator-friendly summary."""
    if tool_name == "search_government_knowledge":
        results = result.get("results", [])
        if not results:
            return "Knowledge search returned no approved sources for this question."
        lines = [f"- {r['content']} (source: {r['source_title']})" for r in results[:3]]
        return "Knowledge grounding:\n" + "\n".join(lines)
    if tool_name == "recall_user_memory":
        memories = result.get("memories", [])
        if not memories:
            return "No remembered facts about the citizen."
        return "Citizen facts:\n" + "\n".join(f"- {m['key']}: {m['value']}" for m in memories[:5])
    if tool_name == "get_active_journeys":
        journeys = result.get("journeys", [])
        if not journeys:
            return "The citizen has no active journeys."
        return "Active journeys:\n" + "\n".join(
            f"- {j['service']} ({j['progress_percentage']}% complete, {j['status']})"
            for j in journeys[:5]
        )
    if tool_name == "get_journey_progress":
        return (
            f"Journey '{result.get('service', '')}' is {result.get('progress_percentage', 0)}% "
            f"complete ({result.get('status', '')}). "
            f"Next step: {result.get('current_step') or 'none'}."
        )
    if tool_name == "prepare_document_upload":
        return (
            "Upload guidance: accepted file types are "
            f"{', '.join(result.get('accepted_file_types', []))} up to "
            f"{result.get('max_bytes', 0)} bytes via the documents API."
        )
    if tool_name == "find_relevant_service":
        matches = result.get("matches", [])
        return (
            "Matching services:\n"
            + "\n".join(f"- {m['name']} (slug: {m['slug']})" for m in matches[:3])
            if matches
            else "No matching services found."
        )
    if tool_name == "save_user_memory":
        return f"Saved memory '{result.get('key')}' = '{result.get('value')}' for the citizen."
    if tool_name == "list_answer_sources":
        sources = result.get("sources", [])
        return (
            "Cited sources:\n" + "\n".join(f"- {s['title']}" for s in sources[:5])
            if sources
            else "No cited sources on record."
        )
    return json.dumps(result, ensure_ascii=False, default=str)[:500]


def _extract_chunks(tool_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rebuild generator-style chunks from the knowledge-search tool result."""
    for call in tool_results:
        if call.get("tool") != "search_government_knowledge":
            continue
        result = call.get("result", {})
        if result.get("status") != "ok":
            return []
        return [
            {
                "chunk_id": r["chunk_id"],
                "content": r["content"],
                "relevance": r.get("relevance"),
                "source": {
                    "title": r.get("source_title", ""),
                    "official_source_url": r.get("official_source_url", ""),
                    "agency": r.get("agency", ""),
                    "is_demo_data": r.get("is_demo_data", False),
                },
            }
            for r in result.get("results", [])
        ]
    return []


def _estimate_tokens(*texts: str) -> int:
    """Rough token estimate (characters / 4) for usage telemetry."""
    return sum(len(text or "") // 4 for text in texts)


@transaction.atomic
def run_agent_turn(
    user,
    conversation: Conversation,
    question: str,
    *,
    journey_id: int | None = None,
    top_k: int | None = None,
) -> ConversationMessage:
    """Run one grounded agent turn and return the persisted assistant message."""
    if conversation.user_id != user.id:
        raise GovMateError("CONVERSATION_NOT_FOUND", "Conversation not found.", status_code=404)

    journey = _journey_context(user, journey_id) if journey_id else conversation.journey
    if journey is not None:
        conversation.journey = journey
        conversation.save(update_fields=["journey", "updated_at"])

    conversation.language = conversation.language or settings.GOVMATE_DEFAULT_LANGUAGE
    top_k = top_k or settings.GOVMATE_SEARCH_TOP_K

    generator = get_generator()
    run = AgentRun.objects.create(
        user=user,
        conversation=conversation,
        status=AgentRun.Status.PROCESSING,
        model_id=getattr(generator, "model_id", None) or "template",
        started_at=timezone.now(),
    )
    started = time.monotonic()
    tool_calls: list[dict[str, Any]] = []
    context_blocks: list[str] = []

    try:
        for tool_name in _plan_tools(question, conversation, journey):
            arguments = _resolve_tool_args(tool_name, question, user, conversation, journey, top_k)
            result = invoke_tool(tool_name, user, **arguments)
            tool_calls.append({"tool": tool_name, "arguments": arguments, "result": result})
            ConversationMessage.objects.create(
                conversation=conversation,
                role=ConversationMessage.Role.TOOL,
                content=json.dumps(result, ensure_ascii=False, default=str),
                metadata={"tool": tool_name, "arguments": arguments},
            )
            block = _compact_tool_context(tool_name, result)
            if block:
                context_blocks.append(block)

        chunks = _extract_chunks(tool_calls)

        ConversationMessage.objects.create(
            conversation=conversation,
            role=ConversationMessage.Role.USER,
            content=question,
            metadata={"journey": journey.id if journey is not None else None},
        )

        generated = generator.generate(question, chunks, journey, extra_context=context_blocks)
        assistant_message = ConversationMessage.objects.create(
            conversation=conversation,
            role=ConversationMessage.Role.ASSISTANT,
            content=generated["content"],
            citations=generated["citations"],
            metadata={
                "run_id": run.id,
                "tools": [call["tool"] for call in tool_calls],
            },
        )

        for index, citation in enumerate(generated["citations"]):
            AnswerCitation.objects.create(
                run=run,
                position=index,
                title=citation.get("title", ""),
                official_source_url=citation.get("official_source_url", ""),
                agency=citation.get("agency", ""),
                is_demo_data=citation.get("is_demo_data", False),
                relevance=citation.get("relevance"),
                chunk_id=chunks[index]["chunk_id"] if index < len(chunks) else None,
            )

        if not conversation.title:
            conversation.title = question[:80]
            conversation.save(update_fields=["title", "updated_at"])

        duration_ms = int((time.monotonic() - started) * 1000)
        arg_texts = [
            json.dumps(call["arguments"], ensure_ascii=False, default=str) for call in tool_calls
        ]
        prompt_tokens = _estimate_tokens(question, *arg_texts)
        completion_tokens = _estimate_tokens(generated["content"])
        run.status = AgentRun.Status.COMPLETED
        run.completed_at = timezone.now()
        run.duration_ms = duration_ms
        run.prompt_tokens = prompt_tokens
        run.completion_tokens = completion_tokens
        run.total_tokens = prompt_tokens + completion_tokens
        run.tool_calls = tool_calls
        run.save(
            update_fields=[
                "status",
                "completed_at",
                "duration_ms",
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "tool_calls",
                "updated_at",
            ]
        )

        return assistant_message

    except Exception as exc:  # record failure on the run, then re-raise
        run.status = AgentRun.Status.FAILED
        run.completed_at = timezone.now()
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.error_code = getattr(exc, "code", None) or exc.__class__.__name__
        run.error_message = str(exc)
        run.tool_calls = tool_calls
        run.save(
            update_fields=[
                "status",
                "completed_at",
                "duration_ms",
                "error_code",
                "error_message",
                "tool_calls",
                "updated_at",
            ]
        )
        raise
