"""Minimal Model Context Protocol (MCP) server exposing GovMate agent tools.

This module implements an MCP stdio server without requiring the ``mcp`` SDK.
It speaks JSON-RPC 2.0 over newline-delimited stdio messages, which is the
transport the official MCP Python SDK uses, so any MCP client (Claude Desktop,
VS Code, generic MCP hosts) can list and call the GovMate tools.

Run with::

    python -m govmate.assistant.mcp_server

The server requires a Django settings module. The citizen the tools operate on
behalf of is taken from ``GOVMATE_MCP_USER_EMAIL`` (defaults to the first
active user) so that server-side tools are scoped to a real account.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from govmate.assistant.tools import TOOL_REGISTRY, invoke_tool

PROTOCOL_VERSION = "2025-06-18"


class McpGovMateServer:
    """JSON-RPC 2.0 MCP server for the GovMate tool registry."""

    def __init__(self, user_email: str | None = None) -> None:
        self.user_email = user_email or os.environ.get("GOVMATE_MCP_USER_EMAIL", "")

    # ------------------------------------------------------------------ #
    # Request routing
    # ------------------------------------------------------------------ #

    def handle(self, raw: str) -> str | None:
        """Handle one raw stdio line; return the response line (or None)."""
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            return self._response(None, error=self._error(-32700, "Parse error"))
        if not isinstance(message, dict):
            return self._response(None, error=self._error(-32600, "Invalid Request"))
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params", {}) or {}

        if method == "initialize":
            return self._response(
                msg_id,
                result={
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "govmate", "version": "0.1.0"},
                },
            )
        if method in {"notifications/initialized", "notifications/cancelled"}:
            return None
        if method == "ping":
            return self._response(msg_id, result={})
        if method == "tools/list":
            return self._response(
                msg_id,
                result={
                    "tools": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "inputSchema": {
                                "type": "object",
                                "properties": tool.parameters.get("properties", {}),
                                "required": tool.parameters.get("required", []),
                            },
                        }
                        for tool in TOOL_REGISTRY.values()
                    ]
                },
            )
        if method == "tools/call":
            return self._handle_tool_call(msg_id, params)
        if method == "resources/list":
            return self._response(msg_id, result={"resources": []})
        if method == "prompts/list":
            return self._response(msg_id, result={"prompts": []})
        return self._response(
            msg_id,
            error=self._error(-32601, f"Method not found: {method}"),
        )

    # ------------------------------------------------------------------ #
    # tools/call
    # ------------------------------------------------------------------ #

    def _handle_tool_call(self, msg_id, params: dict[str, Any]) -> str:
        name = params.get("name")
        if not isinstance(name, str):
            return self._response(msg_id, error=self._error(-32602, "Missing tool name"))
        arguments = params.get("arguments", {}) or {}
        if not isinstance(arguments, dict):
            arguments = {}
        tool = TOOL_REGISTRY.get(name)
        if tool is None:
            return self._response(
                msg_id,
                error=self._error(-32602, f"Unknown tool: {name}"),
            )

        user = self._resolve_user()
        if user is None:
            return self._response(
                msg_id,
                error=self._error(-32000, "No GovMate user is configured for MCP."),
            )

        try:
            result = invoke_tool(name, user, **arguments)
            return self._response(
                msg_id,
                result={
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, ensure_ascii=False, default=str),
                        }
                    ],
                    "isError": result.get("status") in {"error", "not_found"},
                },
            )
        except Exception as exc:  # report tool failures to the client
            return self._response(
                msg_id,
                result={
                    "content": [{"type": "text", "text": f"[tool error] {exc}"}],
                    "isError": True,
                },
            )

    def _resolve_user(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        if self.user_email:
            return User.objects.filter(email=self.user_email).first()
        return User.objects.filter(is_active=True).order_by("id").first()

    # ------------------------------------------------------------------ #
    # JSON-RPC helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _response(msg_id, result=None, error=None) -> str:
        payload: dict[str, Any] = {"jsonrpc": "2.0"}
        if msg_id is not None:
            payload["id"] = msg_id
        if error is not None:
            payload["error"] = error
        else:
            payload["result"] = result if result is not None else {}
        return json.dumps(payload)

    @staticmethod
    def _error(code: int, message: str) -> dict[str, Any]:
        return {"code": code, "message": message}


def serve() -> None:
    """Run the stdio loop until stdin closes."""
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "govmate.config.settings.dev")
    django.setup()

    server = McpGovMateServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        response = server.handle(line)
        if response is not None:
            sys.stdout.write(response + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve()
