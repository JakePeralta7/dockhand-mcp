"""Typed result envelopes returned by the tool helpers.

Returning TypedDicts instead of ``dict[str, Any]`` lets the MCP SDK publish a
real ``outputSchema`` and validate ``structuredContent``.
"""

from __future__ import annotations

from typing import Any, TypedDict


class ListResult(TypedDict):
    """Uniform envelope for paginated list tools."""

    items: list[dict[str, Any]]
    total_count: int | None
    returned_count: int
    has_more: bool
    next_offset: int | None
    query_id: str


class DeletedResult(TypedDict):
    """Envelope for delete operations."""

    deleted: bool
    status: int


def list_result(
    items: list[dict[str, Any]],
    *,
    offset: int,
    total_count: int | None,
    query_id: str,
) -> ListResult:
    """Build the standard pagination envelope from already-sliced items."""
    if total_count is None:
        total_count = offset + len(items)
    has_more = offset + len(items) < total_count
    return {
        "items": items,
        "total_count": total_count,
        "returned_count": len(items),
        "has_more": has_more,
        "next_offset": offset + len(items) if has_more else None,
        "query_id": query_id,
    }


__all__ = ["DeletedResult", "ListResult", "list_result"]
