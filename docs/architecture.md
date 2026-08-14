# GovMate Africa Backend — Architecture

GovMate is an AI-powered government-services caseworker for Cameroon. Citizens
discover services, follow guided journeys, and ask grounded questions in
English or French. Content administrators curate verified knowledge and review
document submissions.

## System context

```
                          ┌───────────────────────┐
                          │   Citizens (EN / FR)   │
                          └───────────┬───────────┘
                                      │ HTTPS (REST / SSE)
                                      ▼
                   ┌──────────────────────────────────┐
                   │          GovMate API (Django)     │
                   │  /api/v1/*  ·  /admin/*  ·  MCP   │
                   └──────┬──────────────┬────────────┘
                          │              │
              ┌───────────▼───┐   ┌──────▼──────┐
              │  CockroachDB  │   │  Object store│
              │  (SQL / JSON) │   │ (S3 or disk) │
              └───────────────┘   └─────────────┘
```

## Layers

| Layer | Packages | Responsibility |
|---|---|---|
| API | `govmate.api`, per-app `views.py`, `serializers.py` | REST/SSE endpoints, auth, throttling, error envelope |
| Domain | `agencies`, `services`, `journeys`, `documents`, `knowledge` | Government catalog, citizen journeys, uploads, approved knowledge |
| Agent | `assistant/agent.py`, `assistant/tools.py` | Tool registry, planning, memory recall, run tracking |
| Retrieval | `knowledge/retrieval.py`, `embeddings.py`, `fields.py` | Semantic search over approved, embedded chunks |
| Storage | `knowledge/storage.py` | Local-disk or S3 object store for files and PDFs |
| Core | `core/models.py`, `exceptions.py`, `permissions.py` | Shared primitives, error envelope, RBAC |

## The agent turn

Every `POST /api/v1/conversations/{id}/ask/` runs one grounded agent turn:

1. An `AgentRun` is created (`pending` → `processing`) to make the turn observable.
2. A deterministic tool plan is derived from the question and journey state
   (knowledge grounding, memory recall, journey/document/source tools).
3. Each tool call is executed and persisted as a `tool` conversation message.
4. The generator (deterministic template, or Bedrock/Claude when configured)
   produces a grounded answer from retrieved chunks plus tool context.
5. `user` + `assistant` messages are persisted; every citation is stored as a
   first-class `AnswerCitation` row.
6. The run is completed with token/duration telemetry.

```
question ──▶ plan_tools() ──▶ invoke_tool() x N ──▶ template/bedrock generator
                │                                      │
                ▼                                      ▼
        tool messages                          assistant message
                │                                      │
                ▼                                      ▼
        AgentRun (telemetry)                   AnswerCitation rows
```

## Data model (abridged)

- `accounts.User` — citizen or content administrator.
- `services.Category / GovernmentService / ServiceStep / RequiredDocumentType`.
- `agencies.GovernmentAgency`.
- `journeys.CitizenJourney / JourneyStepProgress / JourneyEvent`.
- `documents.JourneyDocument` (bytes in object store; metadata in CockroachDB).
- `knowledge.KnowledgeSource / KnowledgeChunk` (vector index).
- `assistant.Conversation / ConversationMessage` (roles: user, assistant, system, tool).
- `assistant.AgentRun` (usage + duration telemetry, tool-call log).
- `assistant.AgentMemory` (persistent, user-scoped, expiring).
- `assistant.AnswerCitation` (first-class source records).

See `architecture.mmd` for the rendered Mermaid diagram.
