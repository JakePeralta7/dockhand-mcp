"""Image, volume and network read and mutation tools."""

from __future__ import annotations

from typing import Any

from dockhand_mcp import runtime
from dockhand_mcp.client import Client, path_segment
from dockhand_mcp.helpers._shared import deleted, paged, write
from dockhand_mcp.results import DeletedResult, ListResult
from dockhand_mcp.schema import (
    Confirm,
    EnvironmentId,
    Force,
    ImageId,
    ImageRef,
    Limit,
    NetworkId,
    Offset,
    ScanAfterPull,
    VolumeName,
)


@runtime.dockhand_errors
def do_list_images(
    client: Client, environment_id: int, offset: int = 0, limit: int = 50
) -> ListResult:
    return paged(
        client,
        "/images",
        params={"env": environment_id},
        offset=offset,
        limit=limit,
    )


@runtime.dockhand_errors
def do_list_volumes(
    client: Client, environment_id: int, offset: int = 0, limit: int = 50
) -> ListResult:
    return paged(
        client,
        "/volumes",
        params={"env": environment_id},
        offset=offset,
        limit=limit,
    )


@runtime.dockhand_errors
def do_list_networks(
    client: Client, environment_id: int, offset: int = 0, limit: int = 50
) -> ListResult:
    return paged(
        client,
        "/networks",
        params={"env": environment_id},
        offset=offset,
        limit=limit,
    )


@runtime.dockhand_errors
def do_pull_image(
    client: Client,
    environment_id: int,
    image: str,
    scan_after_pull: bool = False,
) -> dict[str, Any]:
    return write(
        client,
        "POST",
        "/images/pull",
        params={"env": environment_id},
        json={"image": image, "scanAfterPull": scan_after_pull},
    )


@runtime.dockhand_errors
def do_remove_image(
    client: Client,
    environment_id: int,
    image_id: str,
    force: bool = False,
) -> DeletedResult:
    params: dict[str, Any] = {"env": environment_id}
    if force:
        params["force"] = "true"
    return deleted(
        client,
        "DELETE",
        f"/images/{path_segment(image_id, 'image_id')}",
        params=params,
    )


@runtime.dockhand_errors
def do_remove_volume(
    client: Client,
    environment_id: int,
    name: str,
    force: bool = False,
) -> DeletedResult:
    params: dict[str, Any] = {"env": environment_id}
    if force:
        params["force"] = "true"
    return deleted(
        client,
        "DELETE",
        f"/volumes/{path_segment(name, 'name')}",
        params=params,
    )


@runtime.dockhand_errors
def do_remove_network(client: Client, environment_id: int, network_id: str) -> DeletedResult:
    return deleted(
        client,
        "DELETE",
        f"/networks/{path_segment(network_id, 'network_id')}",
        params={"env": environment_id},
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_images(
    environment_id: EnvironmentId,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List Docker images for an environment."""
    return do_list_images(runtime.get_client(), environment_id, offset, limit)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_volumes(
    environment_id: EnvironmentId,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List Docker volumes for an environment."""
    return do_list_volumes(runtime.get_client(), environment_id, offset, limit)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_networks(
    environment_id: EnvironmentId,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ListResult:
    """List Docker networks for an environment."""
    return do_list_networks(runtime.get_client(), environment_id, offset, limit)


def _register_resource_writes() -> None:
    @runtime.mcp.tool(annotations=runtime.WRITE_SAFE)
    def pull_image(
        environment_id: EnvironmentId,
        image: ImageRef,
        scan_after_pull: ScanAfterPull = False,
    ) -> dict[str, Any]:
        """Pull a Docker image and wait for the synchronous JSON result."""
        return do_pull_image(runtime.get_client(), environment_id, image, scan_after_pull)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def remove_image(
        environment_id: EnvironmentId,
        image_id: ImageId,
        force: Force = False,
        confirm: Confirm = False,
    ) -> DeletedResult:
        """Remove a Docker image by ID or name; requires confirm=true."""
        runtime.require_confirm(confirm, "remove_image")
        return do_remove_image(runtime.get_client(), environment_id, image_id, force)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def remove_volume(
        environment_id: EnvironmentId,
        name: VolumeName,
        force: Force = False,
        confirm: Confirm = False,
    ) -> DeletedResult:
        """Remove a Docker volume by name (data loss); requires confirm=true."""
        runtime.require_confirm(confirm, "remove_volume")
        return do_remove_volume(runtime.get_client(), environment_id, name, force)

    @runtime.mcp.tool(annotations=runtime.WRITE_DESTRUCTIVE)
    def remove_network(
        environment_id: EnvironmentId,
        network_id: NetworkId,
        confirm: Confirm = False,
    ) -> DeletedResult:
        """Remove a Docker network by ID; requires confirm=true."""
        runtime.require_confirm(confirm, "remove_network")
        return do_remove_network(runtime.get_client(), environment_id, network_id)


_WRITE_REGISTRARS = (_register_resource_writes,)


def register_writes() -> None:
    """Register this domain's write tools (idempotency is handled centrally)."""
    for register in _WRITE_REGISTRARS:
        register()


__all__ = [
    "do_list_images",
    "do_list_networks",
    "do_list_volumes",
    "do_pull_image",
    "do_remove_image",
    "do_remove_network",
    "do_remove_volume",
    "list_images",
    "list_networks",
    "list_volumes",
    "register_writes",
]
