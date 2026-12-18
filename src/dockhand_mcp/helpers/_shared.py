"""Small helpers shared by the domain modules."""

from __future__ import annotations

from typing import Any

from dockhand_mcp.client import (
    Client,
    deleted_result,
    get_object,
    json_body,
    list_page,
    request,
)
from dockhand_mcp.results import DeletedResult, ListResult


def paged(
    client: Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    offset: int = 0,
    limit: int = 50,
    items_key: str | None = None,
) -> ListResult:
    """Fetch an array endpoint and return the standard pagination envelope."""
    return list_page(
        client,
        path,
        params=params,
        offset=offset,
        limit=limit,
        items_key=items_key,
    )


def one(
    client: Client,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch a single JSON object."""
    if method.upper() != "GET":
        raise ValueError("one: only GET is supported")
    return get_object(client, path, params=params)


def write(
    client: Client,
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform a mutation and normalize an empty/text body into a dict."""
    return json_body(request(client, method, path, params=params, json=json))


def deleted(
    client: Client,
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> DeletedResult:
    """Perform a delete and return the standard deletion envelope."""
    resp = request(client, method, path, params=params, json=json)
    return deleted_result(resp)


__all__ = ["deleted", "one", "paged", "write"]
