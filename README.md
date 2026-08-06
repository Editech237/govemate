# GovMate Africa

AI-powered government-services caseworker for Cameroon (MVP).

A Django REST backend on **CockroachDB** (vector + structured memory) with an
agentic Bedrock assistant, grounded answers, citizen journeys, and bilingual
(EN/FR) support.

> Status: Phases 1–3 complete. Foundation, government service domain, and
> citizen journeys (state machine, progress, next-step, cross-session
> persistence, audit trail). See `docs/` for the architecture package.

## Stack

- Python 3.10+ (3.12 in the Docker image), Django 5.2, DRF 3.17
- `django-cockroachdb` backend (PostgreSQL-compatible) targeting CockroachDB Cloud
- JWT auth (`djangorestframework-simplejwt`), roles: `citizen`, `admin`
- ruff, mypy, pytest-django, drf-spectacular (OpenAPI)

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

## Verification commands (Phase 1)

```bash
.venv/bin/python manage.py check                 # Django system checks
.venv/bin/ruff check govmate tests && .venv/bin/ruff format --check govmate tests
.venv/bin/python -m mypy govmate                 # type check
DJANGO_SETTINGS_MODULE=govmate.config.settings.test .venv/bin/python -m pytest
curl http://localhost:8000/health/               # {status: ok, checks: {database: ok}}
curl http://localhost:8080                        # CockroachDB console (local node)
```

## API (Phase 1 surface)

All under `/api/v1/`, JWT protected (except register/login). Errors use a
predictable envelope: `{"error": {"code", "message", "details"}}`.

- `POST /auth/register/` — citizen self-registration
- `POST /auth/login/` — returns access + refresh JWT (`email` + `password`)
- `POST /auth/logout/` — blacklist the refresh token
- `POST /auth/token/refresh/`
- `GET/PATCH /auth/me/`
- `GET /api/v1/services/` — active service catalogue (public), filters: `category`, `country`
- `GET /api/v1/services/{slug}/` — detail incl. steps + required documents
- `GET /api/v1/services/categories/` — service categories
- `GET /api/v1/agencies/` — active agencies (public)
- `POST /api/v1/journeys/` — start a journey (`{"service": "<slug>"}`)
- `GET /api/v1/journeys/`, `GET /api/v1/journeys/{id}/` — list/detail (own journeys only)
- `PATCH /api/v1/journeys/{id}/steps/{step_id}/` — update a step (`status`, `citizen_notes`)
- `POST /api/v1/journeys/{id}/cancel/`
- `/api/v1/admin/{agencies,services,categories,steps,required-documents}/` — admin CRUD (role `admin`)
- `GET /health/` — liveness + DB readiness
- `GET /api/schema/`, `GET /api/docs/` — OpenAPI (drf-spectacular)

## Environment variables

See `.env.example`. Never commit a real `.env`.

## Known limitations (current)

- Government service data is clearly-labelled DEMO content; citizen-facing
  values must be replaced with admin-approved content (Phase 4 knowledge layer).
- No document, knowledge, or agent code yet (Phases 4–6).
- Local CockroachDB node is insecure; production must use CockroachDB Cloud + TLS.

## License

TBD — to be finalised before submission.