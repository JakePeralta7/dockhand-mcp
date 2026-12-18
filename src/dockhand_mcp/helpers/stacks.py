"""Compose stack read and lifecycle tools."""

from __future__ import annotations

from typing import Any, Literal

from dockhand_mcp import runtime
from dockhand_mcp.client import Client, path_segment
from dockhand_mcp.helpers._shared import one, paged, write
from dockhand_mcp.results import ListResult
from dockhand_mcp.schema import (
    Build,
    ComposeContent,
    Confirm,
    DeleteFiles,
    EnvironmentId,
    Force,
    ForceRecreate,
    Limit,
    Offset,
    Pull,
    PullBase,
    RawEnvContent,
    RemoveVolumes,
    RespectPolicy,
    RestartMode,
    StackName,
    Start,
)


def _stack_path(name: str, suffix: str = "") -> str:
    return f"/stacks/{path_segment(name, 'name')}{suffix}"


@runtime.dockhand_errors
def do_list_stacks(
    client: Client, environment_id: int, offset: int = 0, limit: int = 50
) -> ListResult:
    return paged(
        client,
        "/stacks",
        params={"env": environment_id},
        offset=offset,
        limit=limit,
        items_key="stacks",
    )


@runtime.dockhand_errors
def do_get_stack_compose(client: Client, environment_id: int, name: str) -> dict[str, Any]:
    return one(
        client,
        "GET",
        _stack_path(name, "/compose"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_get_stack_env_raw(client: Client, environment_id: int, name: str) -> dict[str, Any]:
    return one(
        client,
        "GET",
        _stack_path(name, "/env/raw"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_preview_stack_delete(client: Client, environment_id: int, name: str) -> dict[str, Any]:
    return one(
        client,
        "GET",
        _stack_path(name, "/delete-preview"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_create_stack(
    client: Client,
    environment_id: int,
    name: str,
    compose: str,
    raw_env_content: str | None = None,
    start: bool = True,
    pull: bool = False,
    build: bool = False,
    force_recreate: bool = False,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "compose": compose,
        "start": start,
        "pull": pull,
        "build": build,
        "forceRecreate": force_recreate,
    }
    if raw_env_content is not None:
        body["rawEnvContent"] = raw_env_content
    return write(client, "POST", "/stacks", params={"env": environment_id}, json=body)


@runtime.dockhand_errors
def do_start_stack(client: Client, environment_id: int, name: str) -> dict[str, Any]:
    return write(
        client,
        "POST",
        _stack_path(name, "/start"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_stop_stack(client: Client, environment_id: int, name: str) -> dict[str, Any]:
    return write(
        client,
        "POST",
        _stack_path(name, "/stop"),
        params={"env": environment_id},
    )


@runtime.dockhand_errors
def do_restart_stack(
    client: Client,
    environment_id: int,
    name: str,
    mode: Literal["restart", "ordered", "recreate"] = "restart",
) -> dict[str, Any]:
    if mode not in {"restart", "ordered", "recreate"}:
        raise ValueError(f"mode: must be restart, ordered or recreate (got {mode!r})")
    return write(
        client,
        "POST",
        _stack_path(name, "/restart"),
        params={"env": environment_id, "mode": mode},
    )


@runtime.dockhand_errors
def do_deploy_stack(
    client: Client,
    environment_id: int,
    name: str,
    pull: bool = False,
    respect_pull_policy: bool = False,
    build: bool = False,
    pull_base: bool = False,
    force_recreate: bool = False,
) -> dict[str, Any]:
    body = {
        "pull": pull,
        "respectPullPolicy": respect_pull_policy,
        "build": build,
        "pullBase": pull_base,
        "forceRecreate": force_recreate,
    }
    return write(
        client,
        "POST",
        _stack_path(name, "/deploy"),
        params={"env": environment_id},
        json=body,
    )


@runtime.dockhand_errors
def do_down_stack(
    client: Client,
    environment_id: int,
    name: str,
    remove_volumes: bool = False,
) -> dict[str, Any]:
    return write(
        client,
        "POST",
        _stack_path(name, "/down"),
        params={"env": environment_id},
        json={"removeVolumes": remove_volumes},
    )


@runtime.dockhand_errors
def do_remove_stack(
    client: Client,
    environment_id: int,
    name: str,
    force: bool = False,
    volumes: bool = False,
    files: bool = True,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "env": environment_id,
        "files": "true" if files else "false",
    }
    if force:
        params["force"] = "true"
    if volumes:
        params["volumes"] = "true"
    return write(
        client,
        "DELETE",
        _stack_path(name),
        params=params,
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_stacks(
    environment_id: EnvironmentId,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List compose stacks (internal, external and git) for an environment."""
    return do_list_stacks(runtime.get_client(), environment_id, offset, limit)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_stack_compose(environment_id: EnvironmentId, name: StackName) -> dict[str, Any]:
    """Get a stack's compose file content plus its resolved compose/env paths."""
    return do_get_stack_compose(runtime.get_client(), environment_id, name)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_stack_env_raw(environment_id: EnvironmentId, name: StackName) -> dict[str, Any]:
    """Get a stack's raw .env file content as written, comments preserved."""
    return do_get_stack_env_raw(runtime.get_client(), environment_id, name)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def preview_stack_delete(environment_id: EnvironmentId, name: StackName) -> dict[str, Any]:
    """Preview the directories and named volumes a stack delete would remove."""
    return do_preview_stack_delete(runtime.get_client(), environment_id, name)


def _register_stack_writes() -> None:
    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def create_stack(
        environment_id: EnvironmentId,
        name: StackName,
        compose: ComposeContent,
        raw_env_content: RawEnvContent = None,
        start: Start = True,
        pull: Pull = False,
        build: Build = False,
        force_recreate: ForceRecreate = False,
    ) -> dict[str, Any]:
        """Create a compose stack from compose content and optionally deploy it."""
        return do_create_stack(
            runtime.get_client(),
            environment_id,
            name,
            compose,
            raw_env_content,
            start,
            pull,
            build,
            force_recreate,
        )

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def start_stack(environment_id: EnvironmentId, name: StackName) -> dict[str, Any]:
        """Start a stack (docker compose up) and wait for the JSON result."""
        return do_start_stack(runtime.get_client(), environment_id, name)

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def stop_stack(environment_id: EnvironmentId, name: StackName) -> dict[str, Any]:
        """Stop a stack (docker compose stop) and wait for the JSON result."""
        return do_stop_stack(runtime.get_client(), environment_id, name)

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def restart_stack(
        environment_id: EnvironmentId,
        name: StackName,
        mode: RestartMode = "restart",
    ) -> dict[str, Any]:
        """Restart a stack in restart, ordered or recreate mode."""
        return do_restart_stack(runtime.get_client(), environment_id, name, mode)

    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def deploy_stack(
        environment_id: EnvironmentId,
        name: StackName,
        pull: Pull = False,
        respect_pull_policy: RespectPolicy = False,
        build: Build = False,
        pull_base: PullBase = False,
        force_recreate: ForceRecreate = False,
    ) -> dict[str, Any]:
        """Redeploy a stack (docker compose up) with optional pull/build options."""
        return do_deploy_stack(
            runtime.get_client(),
            environment_id,
            name,
            pull,
            respect_pull_policy,
            build,
            pull_base,
            force_recreate,
        )

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def down_stack(
        environment_id: EnvironmentId,
        name: StackName,
        remove_volumes: RemoveVolumes = False,
        confirm: Confirm = False,
    ) -> dict[str, Any]:
        """Take a stack down (compose down); requires confirm=true."""
        runtime.require_confirm(confirm, "down_stack")
        return do_down_stack(runtime.get_client(), environment_id, name, remove_volumes)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def remove_stack(
        environment_id: EnvironmentId,
        name: StackName,
        force: Force = False,
        volumes: RemoveVolumes = False,
        files: DeleteFiles = True,
        confirm: Confirm = False,
    ) -> dict[str, Any]:
        """Remove a stack and its containers, optionally volumes/files; requires confirm=true."""
        runtime.require_confirm(confirm, "remove_stack")
        return do_remove_stack(runtime.get_client(), environment_id, name, force, volumes, files)


_WRITE_REGISTRARS = (_register_stack_writes,)


def register_writes() -> None:
    """Register this domain's write tools (idempotency is handled centrally)."""
    for register in _WRITE_REGISTRARS:
        register()


__all__ = [
    "do_create_stack",
    "do_deploy_stack",
    "do_down_stack",
    "do_get_stack_compose",
    "do_get_stack_env_raw",
    "do_list_stacks",
    "do_preview_stack_delete",
    "do_remove_stack",
    "do_restart_stack",
    "do_start_stack",
    "do_stop_stack",
    "get_stack_compose",
    "get_stack_env_raw",
    "list_stacks",
    "preview_stack_delete",
    "register_writes",
]
