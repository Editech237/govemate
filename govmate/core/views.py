"""Health-check endpoint.

Reports application liveness and database readiness so deployers can wire a
container orchestrator health probe without exposing sensitive internals.
"""

from __future__ import annotations

import logging

from django.db import connection
from django.db.utils import OperationalError
from django.http import JsonResponse
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@require_GET
def health_check(request) -> JsonResponse:
    checks: dict[str, str] = {}
    database_ok = True

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        checks["database"] = "ok"
    except OperationalError as exc:  # pragma: no cover - depends on env
        database_ok = False
        checks["database"] = "unreachable"
        logger.error("health check: database unreachable", exc_info=exc)

    status = 200 if database_ok else 503
    return JsonResponse(
        {"status": "ok" if database_ok else "degraded", "checks": checks},
        status=status,
    )
