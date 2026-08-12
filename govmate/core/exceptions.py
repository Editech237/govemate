"""Error envelope and DRF exception handler.

Every API error is returned as a predictable envelope::

    {"error": {"code": "...", "message": "...", "details": {...}}}
"""

from __future__ import annotations

from typing import Any

from rest_framework.views import exception_handler as drf_exception_handler


class GovMateError(Exception):
    """Application-level error raised by service/business logic."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Any:
    """Convert any DRF/API exception into the GovMate error envelope."""
    response = drf_exception_handler(exc, context)

    if response is None:
        if isinstance(exc, GovMateError):
            return _envelope_response(exc.code, exc.message, exc.status_code, exc.details)
        return None  # let the 500 handler deal with it

    code = getattr(exc, "default_code", None)
    if not code or code == "error":
        code = _code_for_status(response.status_code)
    detail = response.data

    if code == "invalid" and isinstance(detail, dict):
        code = "VALIDATION_ERROR"

    if isinstance(detail, dict) and "detail" in detail:
        message = detail["detail"]
        details: dict[str, Any] = {}
    elif isinstance(detail, dict):
        message = "One or more fields are invalid."
        details = {str(k): v for k, v in detail.items()}
    else:
        message = detail
        details = {}

    return _envelope_response(
        str(code).upper().replace(" ", "_"),
        str(message),
        response.status_code,
        details,
    )


def _code_for_status(status_code: int) -> str:
    """Fallback envelope code when an exception carries no ``default_code``."""
    return {
        400: "BAD_REQUEST",
        401: "NOT_AUTHENTICATED",
        403: "PERMISSION_DENIED",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        429: "THROTTLED",
    }.get(status_code, "ERROR")


def _envelope_response(
    code: str,
    message: str,
    status_code: int,
    details: dict[str, Any],
) -> Any:
    from rest_framework.response import Response

    return Response(
        {"error": {"code": code, "message": message, "details": details}},
        status=status_code,
    )
