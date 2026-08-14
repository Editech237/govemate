# GovMate MCP Server

GovMate exposes its agent tools through the **Model Context Protocol (MCP)**
over stdio, so MCP hosts (Claude Desktop, IDEs, generic MCP clients) can list
and call the same tools the chat endpoint uses.

## Run the server

```bash
# From the repo root, with the virtualenv active:
python manage.py mcp_server --user admin@example.com
```

or directly:

```bash
GOVMATE_MCP_USER_EMAIL=admin@example.com python -m govmate.assistant.mcp_server
```

The tools act on behalf of the user identified by `--user` (or
`GOVMATE_MCP_USER_EMAIL`); if neither is set, the first active user is used.

## Protocol

The server speaks JSON-RPC 2.0 over newline-delimited stdio (the official MCP
Python SDK transport). Implemented methods:

- `initialize` — negotiates protocol version and capabilities.
- `tools/list` — returns the GovMate tool registry with JSON schemas.
- `tools/call` — invokes a tool with validated arguments.
- `ping` — liveness probe.
- `notifications/initialized` — acknowledged (no response).

## Exposed tools

| Tool | Purpose |
|---|---|
| `search_government_knowledge` | Semantic search over approved knowledge |
| `get_service_details` | Catalogue entry for a service by slug |
| `find_relevant_service` | Find services matching text |
| `create_service_journey` | Start a citizen journey |
| `get_active_journeys` | List active journeys |
| `get_journey_progress` | Journey status + step checklist |
| `update_journey_step` | Mark a step completed/skipped/blocked/… |
| `prepare_document_upload` | Validate upload targets, accepted types |
| `save_user_memory` | Persist a citizen memory fact |
| `recall_user_memory` | Recall active citizen memories |
| `list_answer_sources` | List cited sources behind an answer |

## Example interaction

Send these lines to stdin (one JSON-RPC message per line):

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"find_relevant_service","arguments":{"query":"passport"}}}
```

The server writes one response line per request.

## Integration notes

- Tools resolve their target user server-side (never trust a client-supplied
  user id). This keeps permissions enforced by GovMate, not the MCP client.
- Tool failures are reported as `isError: true` result payloads rather than
  protocol errors, so clients can render them inline.
- The same `TOOL_REGISTRY` backs the chat agent and the MCP server, so the two
  surfaces stay consistent.
