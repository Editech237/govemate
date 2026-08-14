"""Tests for the agent pipeline: tools, memory, runs, citations, streaming, MCP."""

import json

import pytest
from govmate.assistant.mcp_server import McpGovMateServer
from govmate.assistant.models import AgentMemory, AgentRun
from govmate.assistant.tools import TOOL_REGISTRY, get_tool, invoke_tool
from govmate.knowledge.ingestion import ingest_source, review_source
from govmate.knowledge.models import KnowledgeSource
from govmate.services.models import ServiceStep

pytestmark = pytest.mark.django_db

CONVERSATIONS_URL = "/api/v1/conversations/"
MEMORIES_URL = "/api/v1/memories/"
RUNS_URL = "/api/v1/runs/"
CITATIONS_URL = "/api/v1/citations/"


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
# Tool registry
# --------------------------------------------------------------------------- #


def test_tool_registry_has_expected_tools():
    names = set(TOOL_REGISTRY.keys())
    assert {
        "search_government_knowledge",
        "get_service_details",
        "find_relevant_service",
        "create_service_journey",
        "get_active_journeys",
        "get_journey_progress",
        "update_journey_step",
        "prepare_document_upload",
        "save_user_memory",
        "recall_user_memory",
        "list_answer_sources",
    } <= names


def test_unknown_tool_raises():
    from govmate.core.exceptions import GovMateError

    with pytest.raises(GovMateError):
        get_tool("does_not_exist")


def test_invoke_tool_unknown_name_raises(citizen):
    from govmate.core.exceptions import GovMateError

    with pytest.raises(GovMateError):
        invoke_tool("does_not_exist", citizen)


def test_find_relevant_service_tool(citizen, service_factory):
    svc = service_factory(name="Passport application", slug="passport-application")
    result = invoke_tool("find_relevant_service", citizen, query="passport")
    assert result["status"] == "ok"
    assert any(m["slug"] == svc.slug for m in result["matches"])


def test_get_service_details_tool(citizen, service_factory):
    service = service_factory(slug="passport-application")
    ServiceStep.objects.create(service=service, position=1, title="Gather documents")
    result = invoke_tool("get_service_details", citizen, service="passport-application")
    assert result["status"] == "ok"
    assert result["name"] == service.name
    assert len(result["steps"]) == 1


def test_create_journey_tool(citizen, service_factory):
    service = service_factory(slug="birth-certificate")
    ServiceStep.objects.create(service=service, position=1, title="Request")
    result = invoke_tool("create_service_journey", citizen, service="birth-certificate")
    assert result["status"] == "ok"
    assert result["journey_id"]
    assert result["progress_percentage"] == 0


def test_get_active_and_progress_tools(citizen, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step 1")
    journey = _journey(citizen, service)
    active = invoke_tool("get_active_journeys", citizen)
    assert any(j["journey_id"] == journey.id for j in active["journeys"])
    progress = invoke_tool("get_journey_progress", citizen, journey_id=journey.id)
    assert progress["status"] == "ok"
    assert progress["progress_percentage"] == 0
    assert progress["steps"][0]["title"] == "Step 1"


def test_update_journey_step_tool(citizen, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step 1")
    journey = _journey(citizen, service)
    step = journey.steps.first().service_step
    result = invoke_tool(
        "update_journey_step", citizen, journey_id=journey.id, step_id=step.id, status="completed"
    )
    assert result["status"] == "ok"
    journey.refresh_from_db()
    assert journey.progress_percentage == 100


def test_prepare_document_upload_tool(citizen, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step 1")
    journey = _journey(citizen, service)
    result = invoke_tool("prepare_document_upload", citizen, journey_id=journey.id)
    assert result["status"] == "ok"
    assert result["journey_id"] == journey.id
    assert "accepted_file_types" in result


def test_memory_save_and_recall_tools(citizen):
    saved = invoke_tool(
        "save_user_memory", citizen, key="region", value="Centre", memory_type="context"
    )
    assert saved["status"] == "ok"
    assert saved["created"] is True
    recalled = invoke_tool("recall_user_memory", citizen)
    assert any(m["key"] == "region" and m["value"] == "Centre" for m in recalled["memories"])
    again = invoke_tool(
        "save_user_memory", citizen, key="region", value="Littoral", memory_type="context"
    )
    assert again["created"] is False
    recalled2 = invoke_tool("recall_user_memory", citizen)
    assert any(m["key"] == "region" and m["value"] == "Littoral" for m in recalled2["memories"])


def test_memory_expiry(citizen):
    invoke_tool("save_user_memory", citizen, key="temp", value="x", expires_in_days=0)
    from django.utils import timezone

    memory = AgentMemory.objects.get(user=citizen, key="temp")
    memory.expires_at = timezone.now() - timezone.timedelta(hours=1)
    memory.save(update_fields=["expires_at"])
    recalled = invoke_tool("recall_user_memory", citizen)
    assert all(m["key"] != "temp" for m in recalled["memories"])


# --------------------------------------------------------------------------- #
# ask pipeline: run + citations + memory + tool messages
# --------------------------------------------------------------------------- #


def test_ask_creates_agent_run_with_telemetry(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "how do I apply for a passport?")
    assert resp.status_code == 200, resp.data

    run = AgentRun.objects.get(conversation_id=conv["id"])
    assert run.status == AgentRun.Status.COMPLETED
    assert run.total_tokens > 0
    assert run.duration_ms >= 0
    assert any(call["tool"] == "search_government_knowledge" for call in run.tool_calls)


def test_ask_persists_answer_citations(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "what documents do I need?")
    assert resp.status_code == 200
    run = AgentRun.objects.get(conversation_id=conv["id"])
    assert run.citations.count() >= 1
    citation = run.citations.first()
    assert citation.title
    assert citation.position == 0


def test_ask_recalls_saved_memory_in_context(auth_client, citizen, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    _ask(auth_client, conv["id"], "Remember my region is Centre")
    resp = _ask(auth_client, conv["id"], "What do you know about me?")
    assert resp.status_code == 200
    assert AgentMemory.objects.filter(user=citizen, key="region").exists()


def test_ask_streaming_returns_sse(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    resp = _ask(auth_client, conv["id"], "what documents do I need?", stream=True)
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["Content-Type"]
    body = b"".join(resp.streaming_content).decode()
    assert "data: [DONE]" in body
    assert "DEMO" in body
    assert "Passport" in body


# --------------------------------------------------------------------------- #
# Memory / runs / citations API
# --------------------------------------------------------------------------- #


def test_memory_list_and_delete(auth_client, citizen):
    AgentMemory.objects.create(user=citizen, key="region", value="Centre", memory_type="context")
    resp = auth_client.get(MEMORIES_URL)
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    memory_id = resp.json()["results"][0]["id"]

    delete_resp = auth_client.delete(f"{MEMORIES_URL}{memory_id}/")
    assert delete_resp.status_code == 204
    assert auth_client.get(MEMORIES_URL).json()["count"] == 0


def test_memory_create_via_api(auth_client):
    resp = auth_client.post(
        MEMORIES_URL,
        {"key": "language_preference", "value": "French", "memory_type": "preference"},
        format="json",
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["key"] == "language_preference"
    assert body["value"] == "French"


def test_memory_is_user_scoped(auth_client, user_factory):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    AgentMemory.objects.create(user=other, key="secret", value="hidden")
    resp = auth_client.get(MEMORIES_URL)
    assert resp.json()["count"] == 0


def test_runs_list_and_detail(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    _ask(auth_client, conv["id"], "how do I apply?")
    resp = auth_client.get(RUNS_URL)
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    run_id = resp.json()["results"][0]["id"]
    detail = auth_client.get(f"{RUNS_URL}{run_id}/")
    assert detail.status_code == 200
    assert "citations" in detail.json()


def test_runs_are_user_scoped(auth_client, user_factory):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    other_conv = _create_conversation(other_client).json()
    other_client.post(
        f"{CONVERSATIONS_URL}{other_conv['id']}/ask/",
        {"question": "hello"},
        format="json",
    )
    assert auth_client.get(RUNS_URL).json()["count"] == 0


def test_citations_list_and_filter(auth_client, service_factory):
    service = service_factory()
    ServiceStep.objects.create(service=service, position=1, title="Step")
    _approved_source(service)
    conv = _create_conversation(auth_client).json()
    _ask(auth_client, conv["id"], "what documents do I need?")
    run = AgentRun.objects.get(conversation_id=conv["id"])

    resp = auth_client.get(CITATIONS_URL)
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1

    filtered = auth_client.get(CITATIONS_URL, {"run": run.id})
    assert filtered.json()["count"] >= 1

    by_conv = auth_client.get(CITATIONS_URL, {"conversation": conv["id"]})
    assert by_conv.json()["count"] >= 1


def test_citations_are_user_scoped(auth_client, user_factory):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken

    other = user_factory(email="other@example.com")
    other_client = APIClient()
    other_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(other).access_token}"
    )
    other_conv = _create_conversation(other_client).json()
    other_client.post(
        f"{CONVERSATIONS_URL}{other_conv['id']}/ask/",
        {"question": "hello"},
        format="json",
    )
    assert auth_client.get(CITATIONS_URL).json()["count"] == 0


# --------------------------------------------------------------------------- #
# MCP server
# --------------------------------------------------------------------------- #


def test_mcp_initialize(citizen):
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(
        server.handle(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1.0"},
                    },
                }
            )
        )
    )
    assert response["result"]["serverInfo"]["name"] == "govmate"
    assert "tools" in response["result"]["capabilities"]


def test_mcp_tools_list(citizen):
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(
        server.handle(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
    )
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert "search_government_knowledge" in names
    assert "save_user_memory" in names


def test_mcp_tools_call(citizen, service_factory):
    service = service_factory(slug="birth-certificate", name="Birth certificate procedure")
    ServiceStep.objects.create(service=service, position=1, title="Request")
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(
        server.handle(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "find_relevant_service",
                        "arguments": {"query": "birth"},
                    },
                }
            )
        )
    )
    text = response["result"]["content"][0]["text"]
    assert "birth-certificate" in text
    assert response["result"]["isError"] is False


def test_mcp_tools_call_unknown(citizen):
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(
        server.handle(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "nope", "arguments": {}},
                }
            )
        )
    )
    assert response["error"]["code"] == -32602


def test_mcp_unknown_method(citizen):
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(server.handle(json.dumps({"jsonrpc": "2.0", "id": 5, "method": "foo"})))
    assert response["error"]["code"] == -32601


def test_mcp_ping(citizen):
    server = McpGovMateServer(user_email=citizen.email)
    response = json.loads(server.handle(json.dumps({"jsonrpc": "2.0", "id": 6, "method": "ping"})))
    assert response["result"] == {}
