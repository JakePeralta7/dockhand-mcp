"""Container read and lifecycle tools."""

from __future__ import annotations

from typing import Any

from dockhand_mcp import runtime
from dockhand_mcp.client import Client, path_segment
from dockhand_mcp.helpers._shared import deleted, one, paged, write
from dockhand_mcp.results import DeletedResult, ListResult
from dockhand_mcp.schema import (
    Command,
    Confirm,
    ContainerId,
    EnvironmentId,
    ExecUser,
    Force,
    IncludeStopped,
    Limit,
    NewContainerName,
    Offset,
    Since,
    Tail,
    Until,
    WorkingDir,
)


def _container_path(container_id: str, suffix: str = "") -> str:
    return f"/containers/{path_segment(container_id, 'container_id')}{suffix}"


@runtime.dockhand_errors
def do_list_containers(
    client: Client,
    environment_id: int,
    include_stopped: bool = True,
    offset: int = 0,
    limit: int = 50,
) -> ListResult:
    params: dict[str, Any] = {
        "env": environment_id,
        "all": "true" if include_stopped else "false",
    }
    return paged(client, "/containers", params=params, offset=offset, limit=limit)


@runtime.dockhand_errors
def do_get_container(client: Client, environment_id: int, container_id: str) -> dict[str, Any]:
    return one(
        client,
        "GET",
        _container_path(container_id),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_get_container_logs(
    client: Client,
    environment_id: int,
    container_id: str,
    tail: int = 100,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, Any]:
    if not isinstance(tail, int) or isinstance(tail, bool) or not 1 <= tail <= 1000:
        raise ValueError(f"tail: must be between 1 and 1000 (got {tail!r})")
    params: dict[str, Any] = {"env": environment_id, "tail": tail}
    if since:
        params["since"] = since
    if until:
        params["until"] = until
    return one(
        client,
        "GET",
        _container_path(container_id, "/logs"),
        params=params,
    )


@runtime.dockhand_errors
def do_get_container_stats(
    client: Client, environment_id: int, container_id: str
) -> dict[str, Any]:
    return one(
        client,
        "GET",
        _container_path(container_id, "/stats"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_list_containers_stats(
    client: Client,
    environment_id: int,
    offset: int = 0,
    limit: int = 50,
) -> ListResult:
    return paged(
        client,
        "/containers/stats",
        params={"env": environment_id},
        offset=offset,
        limit=limit,
    )


@runtime.dockhand_errors
def do_container_action(
    client: Client, environment_id: int, container_id: str, action: str
) -> dict[str, Any]:
    if action not in {"start", "stop", "restart", "pause", "unpause"}:
        raise ValueError(f"unsupported container action: {action!r}")
    return write(
        client,
        "POST",
        _container_path(container_id, f"/{action}"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_rename_container(
    client: Client, environment_id: int, container_id: str, name: str
) -> dict[str, Any]:
    return write(
        client,
        "POST",
        _container_path(container_id, "/rename"),
        params={"env": environment_id},
        json={"name": name},
    )


@runtime.dockhand_errors
def do_remove_container(
    client: Client,
    environment_id: int,
    container_id: str,
    force: bool = False,
) -> DeletedResult:
    params: dict[str, Any] = {"env": environment_id}
    if force:
        params["force"] = "true"
    return deleted(
        client,
        "DELETE",
        _container_path(container_id),
        params=params,
    )


@runtime.dockhand_errors
def do_exec_container(
    client: Client,
    environment_id: int,
    container_id: str,
    cmd: list[str],
    user: str | None = None,
    working_dir: str | None = None,
) -> dict[str, Any]:
    if not cmd or not all(isinstance(part, str) for part in cmd):
        raise ValueError("cmd: must be a non-empty array of strings")
    body: dict[str, Any] = {"cmd": cmd}
    if user:
        body["user"] = user
    if working_dir:
        body["workingDir"] = working_dir
    # The exec/run endpoint uses ``envId`` rather than ``env``.
    return write(
        client,
        "POST",
        _container_path(container_id, "/exec/run"),
        params={"envId": environment_id},
        json=body,
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_containers(
    environment_id: EnvironmentId,
    include_stopped: IncludeStopped = True,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List containers in an environment, optionally excluding stopped ones."""
    return do_list_containers(runtime.get_client(), environment_id, include_stopped, offset, limit)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_container(environment_id: EnvironmentId, container_id: ContainerId) -> dict[str, Any]:
    """Get the full Docker inspect payload for a container."""
    return do_get_container(runtime.get_client(), environment_id, container_id)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_container_logs(
    environment_id: EnvironmentId,
    container_id: ContainerId,
    tail: Tail = 100,
    since: Since = None,
    until: Until = None,
) -> dict[str, Any]:
    """Get the trailing stdout/stderr logs of a container as a single string."""
    return do_get_container_logs(
        runtime.get_client(), environment_id, container_id, tail, since, until
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_container_stats(environment_id: EnvironmentId, container_id: ContainerId) -> dict[str, Any]:
    """Get a one-shot CPU/memory/network/block-IO stats snapshot for a container."""
    return do_get_container_stats(runtime.get_client(), environment_id, container_id)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_containers_stats(
    environment_id: EnvironmentId,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List CPU/memory/network/block-IO stats for every running container in an environment."""
    return do_list_containers_stats(runtime.get_client(), environment_id, offset, limit)


def _register_container_writes() -> None:
    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def start_container(environment_id: EnvironmentId, container_id: ContainerId) -> dict[str, Any]:
        """Start a stopped container."""
        return do_container_action(runtime.get_client(), environment_id, container_id, "start")

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def stop_container(environment_id: EnvironmentId, container_id: ContainerId) -> dict[str, Any]:
        """Stop a running container."""
        return do_container_action(runtime.get_client(), environment_id, container_id, "stop")

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def restart_container(
        environment_id: EnvironmentId, container_id: ContainerId
    ) -> dict[str, Any]:
        """Restart a container."""
        return do_container_action(runtime.get_client(), environment_id, container_id, "restart")

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def pause_container(environment_id: EnvironmentId, container_id: ContainerId) -> dict[str, Any]:
        """Pause all processes in a running container."""
        return do_container_action(runtime.get_client(), environment_id, container_id, "pause")

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def unpause_container(
        environment_id: EnvironmentId, container_id: ContainerId
    ) -> dict[str, Any]:
        """Resume a paused container."""
        return do_container_action(runtime.get_client(), environment_id, container_id, "unpause")

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def rename_container(
        environment_id: EnvironmentId,
        container_id: ContainerId,
        name: NewContainerName,
    ) -> dict[str, Any]:
        """Rename a container and update any associated auto-update schedule."""
        return do_rename_container(runtime.get_client(), environment_id, container_id, name)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def remove_container(
        environment_id: EnvironmentId,
        container_id: ContainerId,
        force: Force = False,
        confirm: Confirm = False,
    ) -> DeletedResult:
        """Remove a container and its Dockhand schedules/records; requires confirm=true."""
        runtime.require_confirm(confirm, "remove_container")
        return do_remove_container(runtime.get_client(), environment_id, container_id, force)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def exec_container(
        environment_id: EnvironmentId,
        container_id: ContainerId,
        cmd: Command,
        user: ExecUser = None,
        working_dir: WorkingDir = None,
        confirm: Confirm = False,
    ) -> dict[str, Any]:
        """Run a short non-interactive command in a container; requires confirm=true."""
        runtime.require_confirm(confirm, "exec_container")
        return do_exec_container(
            runtime.get_client(), environment_id, container_id, cmd, user, working_dir
        )


_WRITE_REGISTRARS = (_register_container_writes,)


def register_writes() -> None:
    """Register this domain's write tools (idempotency is handled centrally)."""
    for register in _WRITE_REGISTRARS:
        register()


__all__ = [
    "do_container_action",
    "do_exec_container",
    "do_get_container",
    "do_get_container_logs",
    "do_get_container_stats",
    "do_list_containers",
    "do_list_containers_stats",
    "do_remove_container",
    "do_rename_container",
    "get_container",
    "get_container_logs",
    "get_container_stats",
    "list_containers",
    "list_containers_stats",
    "register_writes",
]
