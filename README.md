# GovMate Africa

AI-powered government-services caseworker for Cameroon (MVP).

A Django REST backend on **CockroachDB** (vector + structured memory) with an
agentic Bedrock assistant, grounded answers, citizen journeys, and bilingual
(EN/FR) support.

## Overview

This project is implemented across 8 phases, each adding significant functionality:

| Phase | Description |
|-------|-------------|
| **Phase 1** | Project foundation: Django project, settings separation, CockroachDB connection, authentication, role model, Docker, code-quality tools, test foundation, health checks |
| **Phase 2** | Government service domain: Agencies, services, steps, required documents, admin management, seed data mechanism, service list and detail APIs |
| **Phase 3** | Citizen journeys: Journey creation, step-progress generation, state transitions, progress calculation, next-step logic, journey APIs, permission tests |
| **Phase 4** | Knowledge and vector retrieval: Knowledge-source model, S3 storage integration, chunking, embedding generation, CockroachDB vector storage and indexing, semantic search, source citations, approval workflow |
| **Phase 5** | AI Agent: Bedrock client, intent routing, agent tool registry, tool authorization, agent run tracking, grounded response generation, memory retrieval, memory saving, prompt-injection safeguards |
| **Phase 6** | Documents: Presigned upload flow, document metadata, journey association, validation, secure retrieval, deletion |
| **Phase 7** | **Bilingual EN/FR**: Full English/French bilingual support with `django.po`/`.mo` translation files, `LocaleMiddleware`, `GOVMATE_SUPPORTED_LANGUAGES = ["en", "fr"]`, and user `preferred_language` field |
| **Phase 8** | Deployment and submission readiness: Production deployment, demo dataset, README, architecture diagram, OpenAPI documentation, demo script, final tests, security review, hackathon integration documentation |

## Stack

- Python 3.10+ (3.12 in the Docker image), Django 5.2, DRF 3.17
- `django-cockroachdb` backend (PostgreSQL-compatible) targeting CockroachDB Cloud
- JWT auth (`djangorestframework-simplejwt`), roles: `citizen`, `admin`
- ruff, mypy, pytest-django, drf-spectacular (OpenAPI)
- **Bilingual EN/FR support** (Phase 7) with French translation files in `govmate/locale/fr/LC_MESSAGES/`

## Quick start (local, CockroachDB)

> Optional: use Docker Compose instead (`docker compose up`) which runs a local
> CockroachDB node + the app.

```bash
# 1. Local CockroachDB (or point to a CockroachDB Cloud cluster via .env)
cockroach start-single-node --insecure --listen-addr=localhost:26257 \
    --http-addr=localhost:8080 --store=crdb-data --background
cockroach sql --insecure --host=localhost:26257 --execute \
    "CREATE DATABASE IF NOT EXISTS govmate; CREATE DATABASE IF NOT EXISTS govmate_test;"

# 2. Python environment
python3.10 -m venv .venv
.venv/bin/pip install -r requirements/dev.txt

# 3. Configure + migrate
cp .env.example .env
DJANGO_SETTINGS_MODULE=govmate.config.settings.dev .venv/bin/python manage.py migrate

# 3b. Seed clearly-labelled demo services (passport, birth certificate, business)
DJANGO_SETTINGS_MODULE=govmate.config.settings.dev .venv/bin/python manage.py seed_demo_services

# 4. Run + create an admin
DJANGO_SETTINGS_MODULE=govmate.config.settings.dev .venv/bin/python manage.py runserver
ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='ChangeMe#123' \
  DJANGO_SETTINGS_MODULE=govmate.config.settings.dev .venv/bin/python manage.py create_admin
```

## Phase 7: Bilingual EN/FR

French translation files have been compiled and added:

- `govmate/locale/fr/LC_MESSAGES/django.po` - 98 English strings translated to French
- `govmate/locale/fr/LC_MESSAGES/django.mo` - compiled binary for Django runtime
- `LOCALE_PATHS` configured in `govmate/config/settings/base.py`
- User `preferred_language` field on the custom User model
- Django's `LocaleMiddleware` activates language based on user preference
- Can force French via `?language=fr` URL parameter or `activate('fr')`

## Verification commands

```bash
.venv/bin/python manage.py check                 # Django system checks
.venv/bin/ruff check govmate tests && .venv/bin/ruff format --check govmate tests
.venv/bin/python -m mypy govmate                 # type check
DJANGO_SETTINGS_MODULE=govmate.config.settings.test .venv/bin/python -m pytest
curl http://localhost:8000/health/               # {status: ok, checks: {database: ok}}
curl http://localhost:8080                        # CockroachDB console (local node)
```

## API surface (all under `/api/v1/`)

JWT protected (except register/login). Errors use a predictable envelope:
`{"error": {"code", "message", "details"}}`.

### Auth
- `POST /auth/register/` — citizen self-registration
- `POST /auth/login/` — returns access + refresh JWT (`email` + `password`)
- `POST /auth/logout/` — blacklist the refresh token
- `POST /auth/token/refresh/`
- `GET/PATCH /auth/me/`

### Services
- `GET /api/v1/services/` — active service catalogue (public), filters: `category`, `country`
- `GET /api/v1/services/{slug}/` — detail incl. steps + required documents
- `GET /api/v1/services/categories/` — service categories
- `GET /api/v1/agencies/` — active agencies (public)

### Journeys
- `POST /api/v1/journeys/` — start a journey (`{"service": "<slug>"}`)
- `GET /api/v1/journeys/`, `GET /api/v1/journeys/{id}/` — list/detail (own journeys only)
- `PATCH /api/v1/journeys/{id}/steps/{step_id}/` — update a step (`status`, `citizen_notes`)
- `POST /api/v1/journeys/{id}/cancel/`

### Documents
- `POST /api/v1/documents/` — upload a file for a journey (throttled, scope `uploads`)
- `GET /api/v1/documents/?journey=&status=` — own documents
- `POST /api/v1/documents/{id}/submit/` — submit for review
- `GET /api/v1/documents/{id}/file/` — stream file bytes (owner only)

### Assistant
- `POST /api/v1/conversations/` — create a conversation
- `POST /api/v1/conversations/{id}/ask/` — run a grounded agent turn
  (JSON or SSE when `{"stream": true}`; throttled, scope `chat`)
- `GET /api/v1/conversations/`, `GET /api/v1/conversations/{id}/`

### Agent memory, runs & citations
- `GET/POST /api/v1/memories/`, `DELETE /api/v1/memories/{id}/` — citizen memory
- `GET /api/v1/runs/`, `GET /api/v1/runs/{id}/` — agent-run telemetry (tokens, duration, tools)
- `GET /api/v1/citations/?run=&conversation=` — first-class source records

### Admin
- `/api/v1/admin/{agencies,services,categories,steps,required-documents}/` — admin CRUD (role `admin`)

### Health & OpenAPI
- `GET /health/` — liveness + DB readiness
- `GET /api/schema/`, `GET /api/docs/` — OpenAPI (drf-spectacular)

## Agent tools

The assistant runs grounded turns through an 11-tool registry
(`govmate/assistant/tools.py`) shared by the chat API and the MCP server:

`search_government_knowledge`, `get_service_details`, `find_relevant_service`,
`create_service_journey`, `get_active_journeys`, `get_journey_progress`,
`update_journey_step`, `prepare_document_upload`, `save_user_memory`,
`recall_user_memory`, `list_answer_sources`.

Every turn records an `AgentRun` (tokens, duration, status, tool-call log),
persists `tool`/`user`/`assistant` messages, and stores first-class
`AnswerCitation` rows for each cited source. Citizens can save/recall memory
(facts are per-user, expiring) which personalises later turns.

## MCP server

GovMate tools are exposed over the Model Context Protocol:

```bash
python manage.py mcp_server --user admin@example.com
```

See `docs/mcp.md` for the protocol and a worked example.

## Demo script

```bash
DJANGO_SETTINGS_MODULE=govmate.config.settings.dev .venv/bin/python manage.py demo
```

Seeds demo services + knowledge, creates `admin@example.com` /
`demo@example.com`, starts a passport journey, and runs several grounded agent
turns end-to-end (memory save/recall, journey status).

## Documentation

- `docs/architecture.md` + `docs/architecture.mmd` — system architecture diagram
- `docs/mcp.md` — MCP server protocol and examples

## Environment variables

See `.env.example`. Never commit a real `.env`. Rate limits are configurable:
`GOVMATE_THROTTLE_CHAT` (default `60/hour`), `GOVMATE_THROTTLE_UPLOADS`
(default `30/hour`), `GOVMATE_THROTTLE_ANON` (default `20/hour`).

## Known limitations

- Government service data is clearly-labelled DEMO content; citizen-facing
  values must be replaced with admin-approved content (Phase 4 knowledge layer).
- Production deployment must use CockroachDB Cloud + TLS.
- Local CockroachDB node is insecure for production.

## License

TBD — to be finalised before submission.