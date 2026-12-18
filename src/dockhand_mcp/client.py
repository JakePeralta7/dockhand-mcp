"""The only place dockhand-mcp talks HTTP.

Provides a small, pagination-aware wrapper around an ``httpx.Client`` so domain
helpers never touch httpx directly. All paths are joined onto
``{DOCKHAND_URL}/api``.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import httpx

from dockhand_mcp import runtime
from dockhand_mcp.results import DeletedResult, ListResult, list_result

MAX_PAGE_LIMIT = runtime.DEFAULT_MAX_ROWS

_DEFAULT_LIMITS = httpx.Limits(
    max_connections=20,
    max_keepalive_connections=5,
    keepalive_expiry=30.0,
)

_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Public alias so helpers never import httpx directly (contract-enforced).
Client = httpx.Client


def create_transport(
    *, verify: bool = True, limits: httpx.Limits | None = None
) -> httpx.BaseTransport:
    """Create an HTTP transport with pooling and the requested TLS policy.

    The transport must carry ``verify`` itself: ``httpx.Client`` ignores its own
    ``verify`` argument whenever a custom transport is supplied.
    """
    return httpx.HTTPTransport(verify=verify, limits=limits or _DEFAULT_LIMITS)


def path_segment(value: str, label: str = "id") -> str:
    """Validate a single URL path segment and percent-encode it.

    Rejects path traversal and separator characters; the remaining characters
    are percent-encoded so a value can only ever occupy one segment.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: must be a non-empty string")
    if value in {".", ".."} or any(ch in value for ch in "/\\?#\x00\r\n"):
        raise ValueError(f"{label}: must not contain '/', '\\\\', '?', '#', or control characters")
    if len(value) > 255:
        raise ValueError(f"{label}: must be at most 255 characters")
    return quote(value, safe="")


def request(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Send a request against the Dockhand REST API and raise on non-2xx.

    ``path`` is relative to ``/api`` (leading slash optional). Non-2xx
    responses raise :class:`httpx.HTTPStatusError`, which the
    ``@runtime.dockhand_errors`` decorator converts into a coded ToolError.
    """
    if method.upper() in _WRITE_METHODS:
        runtime.ensure_writes_allowed()
    url = path if path.startswith("/") else f"/{path}"
    resp = client.request(method, url, params=params, json=json, headers=headers)
    resp.raise_for_status()
    return resp


def _parse_sse_result(text: str, status: int) -> dict[str, Any]:
    """Extract the final JSON payload from a Server-Sent Events stream.

    Dockhand answers long-running endpoints with JSON when
    ``Accept: application/json`` is sent, but if a proxy still returns SSE we
    keep the final ``result`` event (or the last JSON data event) instead of
    failing the whole write.
    """
    events: list[tuple[str | None, str]] = []
    event_name: str | None = None
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name, data_lines
        if data_lines:
            events.append((event_name, "\n".join(data_lines)))
        event_name = None
        data_lines = []

    for line in text.splitlines():
        if not line.strip():
            flush()
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "event":
            event_name = value
        elif field == "data":
            data_lines.append(value)
    flush()

    for name, data in reversed(events):
        if name != "result":
            continue
        try:
            payload = json.loads(data)
        except ValueError:
            continue
        if isinstance(payload, dict):
            return payload
    for _, data in reversed(events):
        try:
            payload = json.loads(data)
        except ValueError:
            continue
        if isinstance(payload, dict):
            return payload
    last_data = events[-1][1] if events else text
    return {"success": True, "status": status, "output": last_data[:10_000]}


def json_body(resp: httpx.Response) -> dict[str, Any]:
    """Return a JSON object, or a small success envelope for empty/text bodies."""
    if resp.status_code == 204 or not resp.content:
        return {"success": True, "status": resp.status_code}
    content_type = resp.headers.get("content-type", "").lower()
    if "text/event-stream" in content_type:
        return _parse_sse_result(resp.text, resp.status_code)
    try:
        payload = resp.json()
    except ValueError:
        return {"success": True, "status": resp.status_code, "output": resp.text[:10_000]}
    if isinstance(payload, dict):
        return payload
    return {"items": payload, "status": resp.status_code}


def get_json(
    client: httpx.Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> Any:
    """GET a JSON document, mapping an HTML/non-JSON body to a clear error."""
    resp = request(client, "GET", path, params=params)
    try:
        return resp.json()
    except ValueError as exc:
        raise runtime.DockhandMcpError(
            "BAD_RESPONSE",
            "Dockhand returned a non-JSON response; check DOCKHAND_URL and that "
            "the path is the Dockhand base URL",
        ) from exc


def get_object(
    client: httpx.Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """GET a JSON object."""
    payload = get_json(client, path, params=params)
    if not isinstance(payload, dict):
        raise runtime.DockhandMcpError(
            "BAD_RESPONSE",
            f"Dockhand returned an unexpected response for {path}: expected a JSON object",
        )
    return payload


def validate_page(offset: int, limit: int, max_rows: int | None = None) -> tuple[int, int]:
    """Validate and clamp the offset/limit pair used by paginated list tools."""
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise ValueError(f"offset: must be >= 0 (got {offset!r})")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError(f"limit: must be >= 1 (got {limit!r})")
    cap = runtime.get_max_rows() if max_rows is None else max_rows
    return offset, min(limit, cap)


def extract_rows(payload: Any, items_key: str | None = None) -> list[dict[str, Any]]:
    """Normalize a bare array or ``{items/...: [...]}`` body into row dicts."""
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        keys: list[str] = []
        if items_key:
            keys.append(items_key)
        keys.extend(("items", "data"))
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    raise runtime.DockhandMcpError(
        "BAD_RESPONSE",
        "Dockhand returned an unexpected response: expected a JSON array",
    )


def list_page(
    client: httpx.Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    offset: int = 0,
    limit: int = 50,
    items_key: str | None = None,
) -> ListResult:
    """Fetch an array endpoint and slice it into the standard envelope.

    Dockhand's container/stack/image/volume/network list endpoints return full
    arrays without server-side pagination, so the slice and ``has_more`` flag
    are computed client-side.
    """
    offset, limit = validate_page(offset, limit)
    payload = get_json(client, path, params=params)
    rows = extract_rows(payload, items_key)
    items = rows[offset : offset + limit]
    return list_result(
        items,
        offset=offset,
        total_count=len(rows),
        query_id=runtime.current_query_id() or runtime.new_correlation_id(),
    )


def deleted_result(resp: httpx.Response) -> DeletedResult:
    """Build the standard deletion envelope."""
    return {"deleted": True, "status": resp.status_code}


__all__ = [
    "Client",
    "MAX_PAGE_LIMIT",
    "create_transport",
    "deleted_result",
    "extract_rows",
    "get_json",
    "get_object",
    "json_body",
    "list_page",
    "path_segment",
    "request",
    "validate_page",
]
