"""Agent tool registry for the GovMate caseworker assistant.

Tools are the unit of agent capability: each has a name, a description, a JSON
schema describing its parameters, and a handler. The registry is the single
source of truth used by the ask pipeline, the MCP server, and introspection.

Handlers receive the authenticated user plus validated keyword arguments and
return JSON-serialisable dictionaries. Handlers never raise for expected
"not found" conditions; they return a structured ``{"status": ...}`` result so
the agent can react gracefully.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from govmate.core.exceptions import GovMateError
from govmate.documents.services import upload_journey_document
from govmate.journeys.models import CitizenJourney
from govmate.journeys.services import create_journey, update_step_status
from govmate.knowledge.retrieval import search_knowledge
from govmate.services.models import GovernmentService, RequiredDocumentType, ServiceStep

from .models import AgentMemory, AnswerCitation


@dataclass(frozen=True)
class AgentTool:
    """A single callable agent capability."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict[str, Any]]


# --------------------------------------------------------------------------- #
# Tool handlers
# --------------------------------------------------------------------------- #


def _active_journeys(user):
    return (
        CitizenJourney.objects.filter(user=user)
        .exclude(status__in=[CitizenJourney.Status.COMPLETED, CitizenJourney.Status.CANCELLED])
        .select_related("service", "current_step")
        .order_by("-updated_at")
    )


def search_government_knowledge(user, *, query, language=None, service=None, limit=5):
    """Search approved government knowledge. `user` is unused but kept for a uniform signature."""
    del user
    results = search_knowledge(
        query,
        language=language or settings.GOVMATE_DEFAULT_LANGUAGE,
        service=service or None,
        limit=min(int(limit or 5), 20),
    )
    return {
        "status": "ok",
        "query": query,
        "results": [
            {
                "chunk_id": r["chunk_id"],
                "content": r["content"],
                "relevance": r["relevance"],
                "source_title": r["source"]["title"],
                "official_source_url": r["source"]["official_source_url"],
                "agency": r["source"]["agency"],
                "is_demo_data": r["source"]["is_demo_data"],
            }
            for r in results
        ],
    }


def get_service_details(user, *, service):
    """Return the full catalogue entry for a service (by slug)."""
    del user
    obj = (
        GovernmentService.objects.filter(slug=service, is_active=True)
        .select_related("agency", "category")
        .prefetch_related("steps", "required_documents")
        .first()
    )
    if obj is None:
        return {"status": "not_found", "service": service}
    return {
        "status": "ok",
        "id": obj.id,
        "slug": obj.slug,
        "name": obj.name,
        "agency": obj.agency.name,
        "category": obj.category.name,
        "short_description": obj.short_description,
        "estimated_processing_time_text": obj.estimated_processing_time_text,
        "steps": [
            {"position": s.position, "title": s.title, "is_mandatory": s.is_mandatory}
            for s in obj.steps.filter(is_active=True).order_by("position", "id")
        ],
        "required_documents": [
            {
                "name": d.name,
                "is_mandatory": d.is_mandatory,
                "accepted_file_types": d.accepted_file_types,
            }
            for d in obj.required_documents.all()
        ],
    }


def find_relevant_service(user, *, query):
    """Find active services matching a citizen's query text."""
    del user
    from django.db.models import Q

    qs = (
        GovernmentService.objects.filter(is_active=True)
        .select_related("agency", "category")
        .filter(
            Q(name__icontains=query)
            | Q(short_description__icontains=query)
            | Q(eligibility_summary__icontains=query)
            | Q(full_description__icontains=query)
        )[:5]
    )
    matches = [
        {
            "slug": s.slug,
            "name": s.name,
            "agency": s.agency.name,
            "category": s.category.name,
            "short_description": s.short_description,
        }
        for s in qs
    ]
    return {"status": "ok", "query": query, "matches": matches}


def create_service_journey(user, *, service):
    """Create a new citizen journey for a service (by slug)."""
    obj = GovernmentService.objects.filter(slug=service, is_active=True).first()
    if obj is None:
        return {"status": "not_found", "service": service}
    try:
        journey = create_journey(user, obj)
    except GovMateError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    return {
        "status": "ok",
        "journey_id": journey.id,
        "service": obj.name,
        "journey_status": journey.status,
        "progress_percentage": journey.progress_percentage,
    }


def get_active_journeys(user, *, include_completed=False):
    """List the citizen's active journeys (or all when requested)."""
    qs = _active_journeys(user)
    if include_completed:
        qs = CitizenJourney.objects.filter(user=user).select_related("service", "current_step")
    journeys = [
        {
            "journey_id": j.id,
            "service": j.service.name,
            "status": j.status,
            "progress_percentage": j.progress_percentage,
            "current_step": j.current_step.title if j.current_step_id else None,
        }
        for j in qs[:10]
    ]
    return {"status": "ok", "journeys": journeys}


def get_journey_progress(user, *, journey_id):
    """Return a single journey's progress including its step checklist."""
    journey = (
        CitizenJourney.objects.filter(pk=journey_id, user=user)
        .select_related("service", "current_step")
        .prefetch_related("steps__service_step")
        .first()
    )
    if journey is None:
        return {"status": "not_found", "journey_id": journey_id}
    steps = list(journey.steps.order_by("service_step__position", "service_step__id"))
    current_step = journey.current_step
    return {
        "status": "ok",
        "journey_id": journey.id,
        "service": journey.service.name,
        "journey_status": journey.status,
        "progress_percentage": journey.progress_percentage,
        "current_step": current_step.title if current_step is not None else None,
        "steps": [
            {
                "service_step": p.service_step_id,
                "title": p.service_step.title,
                "status": p.status,
            }
            for p in steps
        ],
    }


def update_journey_step(user, *, journey_id, step_id, status):
    """Mark a journey step as completed/in_progress/skipped/blocked."""
    journey = CitizenJourney.objects.filter(pk=journey_id, user=user).first()
    if journey is None:
        return {"status": "not_found", "journey_id": journey_id}
    step = ServiceStep.objects.filter(pk=step_id, service=journey.service).first()
    if step is None:
        return {"status": "not_found", "step_id": step_id}
    try:
        journey = update_step_status(journey, step, status)
    except GovMateError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    return {
        "status": "ok",
        "journey_id": journey.id,
        "step_id": step_id,
        "step_status": status,
        "progress_percentage": journey.progress_percentage,
    }


def prepare_document_upload(user, *, journey_id, step_id=None, required_document_id=None):
    """Validate upload targets and return upload guidance for a journey."""
    journey = (
        CitizenJourney.objects.filter(pk=journey_id, user=user)
        .select_related("service", "current_step")
        .first()
    )
    if journey is None:
        return {"status": "not_found", "journey_id": journey_id}

    step = None
    if step_id:
        step = ServiceStep.objects.filter(pk=step_id, service=journey.service).first()
        if step is None:
            return {"status": "not_found", "step_id": step_id}

    required_document = None
    if required_document_id:
        required_document = RequiredDocumentType.objects.filter(pk=required_document_id).first()
        if required_document is None or required_document.service_id != journey.service_id:
            return {"status": "not_found", "required_document_id": required_document_id}

    accepted = (
        [t.strip().lower() for t in required_document.accepted_file_types.split(",")]
        if required_document and required_document.accepted_file_types.strip()
        else list(settings.GOVMATE_ALLOWED_DOCUMENT_EXTENSIONS)
    )
    return {
        "status": "ok",
        "journey_id": journey.id,
        "step_id": step.id if step else None,
        "required_document_id": required_document.id if required_document else None,
        "accepted_file_types": accepted,
        "max_bytes": settings.GOVMATE_MAX_DOCUMENT_BYTES,
        "storage_backend": settings.GOVMATE_STORAGE_BACKEND,
    }


def save_user_memory(user, *, key, value, memory_type="other", expires_in_days=None):
    """Persist a memory fact about the citizen (upsert by key)."""
    memory_type = memory_type if memory_type in AgentMemory.MemoryType.values else "other"
    expires_at = None
    if expires_in_days:
        from datetime import timedelta

        expires_at = timezone.now() + timedelta(days=int(expires_in_days))
    memory, created = AgentMemory.objects.update_or_create(
        user=user,
        key=key,
        defaults={
            "value": value,
            "memory_type": memory_type,
            "source": AgentMemory.Source.EXPLICIT,
            "expires_at": expires_at,
            "is_active": True,
        },
    )
    return {
        "status": "ok",
        "memory_id": memory.id,
        "key": key,
        "memory_type": memory.memory_type,
        "created": created,
    }


def recall_user_memory(user, *, memory_type=None):
    """Recall the citizen's active, unexpired memories."""
    qs = AgentMemory.objects.filter(user=user, is_active=True)
    if memory_type:
        qs = qs.filter(memory_type=memory_type)
    now = timezone.now()
    memories = [
        {
            "key": m.key,
            "value": m.value,
            "memory_type": m.memory_type,
            "source": m.source,
            "expires_at": m.expires_at.isoformat() if m.expires_at else None,
        }
        for m in qs
        if m.expires_at is None or m.expires_at > now
    ]
    return {"status": "ok", "memories": memories}


def list_answer_sources(user, *, run_id=None, conversation_id=None):
    """List the cited sources behind an assistant answer."""
    qs = AnswerCitation.objects.filter(run__user=user)
    if run_id:
        qs = qs.filter(run_id=run_id)
    if conversation_id:
        qs = qs.filter(run__conversation_id=conversation_id)
    sources = [
        {
            "position": c.position,
            "title": c.title,
            "official_source_url": c.official_source_url,
            "agency": c.agency,
            "is_demo_data": c.is_demo_data,
            "relevance": c.relevance,
            "chunk_id": c.chunk_id,
        }
        for c in qs.order_by("run_id", "position")[:50]
    ]
    return {"status": "ok", "sources": sources}


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #


TOOL_REGISTRY: dict[str, AgentTool] = {}


def _register(tool: AgentTool) -> None:
    TOOL_REGISTRY[tool.name] = tool


def _register_defaults() -> None:
    _register(
        AgentTool(
            name="search_government_knowledge",
            description=(
                "Semantic search over approved, verified government knowledge. Use it to answer "
                "citizens' questions about procedures, eligibility and required documents."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The citizen's question."},
                    "language": {"type": "string", "enum": ["en", "fr"]},
                    "service": {"type": "string", "description": "Optional service slug filter."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
            handler=search_government_knowledge,
        )
    )
    _register(
        AgentTool(
            name="get_service_details",
            description="Fetch the full catalogue entry for a single government service by slug.",
            parameters={
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
            handler=get_service_details,
        )
    )
    _register(
        AgentTool(
            name="find_relevant_service",
            description="Find active government services matching a citizen's query text.",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            handler=find_relevant_service,
        )
    )
    _register(
        AgentTool(
            name="create_service_journey",
            description="Start a new citizen journey for a service (by slug).",
            parameters={
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
            handler=create_service_journey,
        )
    )
    _register(
        AgentTool(
            name="get_active_journeys",
            description="List the citizen's active journeys and their progress.",
            parameters={
                "type": "object",
                "properties": {
                    "include_completed": {
                        "type": "boolean",
                        "description": "Include completed/cancelled journeys.",
                    }
                },
            },
            handler=get_active_journeys,
        )
    )
    _register(
        AgentTool(
            name="get_journey_progress",
            description="Return one journey's status, progress and step checklist.",
            parameters={
                "type": "object",
                "properties": {"journey_id": {"type": "integer"}},
                "required": ["journey_id"],
            },
            handler=get_journey_progress,
        )
    )
    _register(
        AgentTool(
            name="update_journey_step",
            description="Mark a journey step as completed, in_progress, skipped or blocked.",
            parameters={
                "type": "object",
                "properties": {
                    "journey_id": {"type": "integer"},
                    "step_id": {"type": "integer"},
                    "status": {
                        "type": "string",
                        "enum": ["pending", "in_progress", "completed", "skipped", "blocked"],
                    },
                },
                "required": ["journey_id", "step_id", "status"],
            },
            handler=update_journey_step,
        )
    )
    _register(
        AgentTool(
            name="prepare_document_upload",
            description="Validate an upload target and return accepted file types for a journey.",
            parameters={
                "type": "object",
                "properties": {
                    "journey_id": {"type": "integer"},
                    "step_id": {"type": "integer"},
                    "required_document_id": {"type": "integer"},
                },
                "required": ["journey_id"],
            },
            handler=prepare_document_upload,
        )
    )
    _register(
        AgentTool(
            name="save_user_memory",
            description="Persist a memory fact about the citizen so future turns are personalised.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                    "memory_type": {
                        "type": "string",
                        "enum": ["preference", "context", "eligibility", "document", "other"],
                    },
                    "expires_in_days": {"type": "integer"},
                },
                "required": ["key", "value"],
            },
            handler=save_user_memory,
        )
    )
    _register(
        AgentTool(
            name="recall_user_memory",
            description="Recall the citizen's active memories to personalise the answer.",
            parameters={
                "type": "object",
                "properties": {
                    "memory_type": {
                        "type": "string",
                        "enum": ["preference", "context", "eligibility", "document", "other"],
                    }
                },
            },
            handler=recall_user_memory,
        )
    )
    _register(
        AgentTool(
            name="list_answer_sources",
            description=(
                "List the cited sources behind an assistant answer (by run or conversation)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "run_id": {"type": "integer"},
                    "conversation_id": {"type": "integer"},
                },
            },
            handler=list_answer_sources,
        )
    )


_register_defaults()


def get_tool(name: str) -> AgentTool:
    tool = TOOL_REGISTRY.get(name)
    if tool is None:
        raise GovMateError("TOOL_NOT_FOUND", f"Unknown tool '{name}'.", status_code=404)
    return tool


def invoke_tool(name: str, user, **kwargs) -> dict[str, Any]:
    """Invoke a tool by name with a user and kwargs, wrapping unexpected errors."""
    tool = get_tool(name)
    try:
        result = tool.handler(user=user, **kwargs)
    except GovMateError:
        raise
    except Exception as exc:  # keep the run observable even if a tool crashes
        return {
            "status": "error",
            "code": exc.__class__.__name__,
            "message": str(exc),
        }
    return result


@transaction.atomic
def upload_document_for_journey(user, journey_id, file, step_id=None, required_document_id=None):
    """Convenience wrapper: store a file for a journey via the documents app."""
    journey = CitizenJourney.objects.select_for_update().filter(pk=journey_id, user=user).first()
    if journey is None:
        return {"status": "not_found", "journey_id": journey_id}
    try:
        document = upload_journey_document(
            user,
            journey,
            file,
            step_id=step_id,
            required_document_id=required_document_id,
        )
    except GovMateError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    return {"status": "ok", "document_id": document.id, "status_label": document.status}
