"""Health, environments, system info, dashboard stats, activity and jobs."""

from __future__ import annotations

from typing import Any

from dockhand_mcp import runtime
from dockhand_mcp.client import (
    Client,
    get_json,
    get_object,
    list_page,
    path_segment,
    validate_page,
)
from dockhand_mcp.results import ListResult, list_result
from dockhand_mcp.schema import (
    ActionsFilter,
    ContainerIdFilter,
    ContainerNameFilter,
    EnvironmentId,
    FromDate,
    JobId,
    LabelsFilter,
    Limit,
    Offset,
    OptionalEnvironmentId,
    ToDate,
)


@runtime.dockhand_errors
def do_health(client: Client) -> dict[str, Any]:
    """Return the Dockhand liveness probe."""
    payload = get_json(client, "/health")
    if not isinstance(payload, dict):
        raise runtime.DockhandMcpError(
            "BAD_RESPONSE", "Dockhand returned an unexpected response for /health"
        )
    return payload


@runtime.dockhand_errors
def do_list_environments(client: Client, offset: int = 0, limit: int = 50) -> ListResult:
    """List Docker environments (hosts) known to Dockhand."""
    return list_page(client, "/environments", offset=offset, limit=limit)


@runtime.dockhand_errors
def do_get_environment(client: Client, environment_id: int) -> dict[str, Any]:
    """Get one Docker environment by id."""
    return get_object(client, f"/environments/{environment_id}")


@runtime.dockhand_errors
def do_get_system_info(client: Client, environment_id: int) -> dict[str, Any]:
    """Get aggregated Docker daemon, host, runtime, database and count info."""
    return get_object(client, "/system", params={"env": environment_id})


@runtime.dockhand_errors
def do_get_dashboard_stats(client: Client, environment_id: int | None = None) -> dict[str, Any]:
    """Get aggregated dashboard stats per environment, or for one environment."""
    params = {"env": environment_id} if environment_id is not None else None
    payload = get_json(client, "/dashboard/stats", params=params)
    if isinstance(payload, dict):
        environments = [payload]
    elif isinstance(payload, list):
        environments = [row for row in payload if isinstance(row, dict)]
    else:
        raise runtime.DockhandMcpError(
            "BAD_RESPONSE", "Dockhand returned an unexpected dashboard stats response"
        )
    return {
        "environments": environments,
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.dockhand_errors
def do_list_activity(
    client: Client,
    *,
    environment_id: int | None = None,
    container_id: str | None = None,
    container_name: str | None = None,
    actions: str | None = None,
    labels: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> ListResult:
    """Query container activity events with filters and offset/limit pagination."""
    offset, limit = validate_page(offset, limit)
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if environment_id is not None:
        params["environmentId"] = environment_id
    if container_id:
        params["containerId"] = container_id
    if container_name:
        params["containerName"] = container_name
    if actions:
        params["actions"] = actions
    if labels:
        params["labels"] = labels
    if from_date:
        params["fromDate"] = from_date
    if to_date:
        params["toDate"] = to_date

    payload = get_json(client, "/activity", params=params)
    if not isinstance(payload, dict):
        raise runtime.DockhandMcpError(
            "BAD_RESPONSE", "Dockhand returned an unexpected activity response"
        )
    events = payload.get("events")
    rows = [row for row in events if isinstance(row, dict)] if isinstance(events, list) else []
    items = rows[:limit]
    total = payload.get("total")
    if not isinstance(total, int) or isinstance(total, bool):
        total = offset + len(items)
    return list_result(
        items,
        offset=offset,
        total_count=total,
        query_id=runtime.current_query_id() or runtime.new_correlation_id(),
    )


@runtime.dockhand_errors
def do_get_job(client: Client, job_id: str) -> dict[str, Any]:
    """Poll a background job's status and accumulated output lines."""
    segment = path_segment(job_id, "job_id")
    return get_object(client, f"/jobs/{segment}")


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def health() -> dict[str, Any]:
    """Check Dockhand's liveness endpoint."""
    return do_health(runtime.get_client())


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_environments(offset: Offset = 0, limit: Limit = 50) -> ListResult:
    """List Docker environments (hosts) known to Dockhand."""
    return do_list_environments(runtime.get_client(), offset, limit)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_environment(environment_id: EnvironmentId) -> dict[str, Any]:
    """Get one Docker environment by id."""
    return do_get_environment(runtime.get_client(), environment_id)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_system_info(environment_id: EnvironmentId) -> dict[str, Any]:
    """Get aggregated Docker daemon, host, runtime, database and count info."""
    return do_get_system_info(runtime.get_client(), environment_id)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_dashboard_stats(
    environment_id: OptionalEnvironmentId = None,
) -> dict[str, Any]:
    """Get aggregated dashboard statistics, optionally for one environment."""
    return do_get_dashboard_stats(runtime.get_client(), environment_id)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_activity(
    environment_id: OptionalEnvironmentId = None,
    container_id: ContainerIdFilter = None,
    container_name: ContainerNameFilter = None,
    actions: ActionsFilter = None,
    labels: LabelsFilter = None,
    from_date: FromDate = None,
    to_date: ToDate = None,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List container activity events with filters and pagination."""
    return do_list_activity(
        runtime.get_client(),
        environment_id=environment_id,
        container_id=container_id,
        container_name=container_name,
        actions=actions,
        labels=labels,
        from_date=from_date,
        to_date=to_date,
        offset=offset,
        limit=limit,
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_job(job_id: JobId) -> dict[str, Any]:
    """Poll a background job's status and accumulated output lines."""
    return do_get_job(runtime.get_client(), job_id)


def register_writes() -> None:
    """This domain has no write tools."""


__all__ = [
    "do_get_dashboard_stats",
    "do_get_environment",
    "do_get_job",
    "do_get_system_info",
    "do_health",
    "do_list_activity",
    "do_list_environments",
    "get_dashboard_stats",
    "get_environment",
    "get_job",
    "get_system_info",
    "health",
    "list_activity",
    "list_environments",
]
