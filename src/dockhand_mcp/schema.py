"""Shared argument schemas for tool registrations.

Keeping descriptions and constraints in one place means the MCP input schema
and the helper signatures cannot drift apart.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

EnvironmentId = Annotated[
    int,
    Field(
        description="Dockhand environment ID from list_environments.",
        ge=1,
    ),
]

OptionalEnvironmentId = Annotated[
    int | None,
    Field(
        description="Optional Dockhand environment ID from list_environments.",
        ge=1,
    ),
]

ContainerId = Annotated[
    str,
    Field(
        description="Container ID or name from list_containers.",
        min_length=1,
        max_length=128,
    ),
]

StackName = Annotated[
    str,
    Field(
        description="Stack name from list_stacks.",
        min_length=1,
        max_length=255,
    ),
]

VolumeName = Annotated[
    str,
    Field(
        description="Volume name from list_volumes.",
        min_length=1,
        max_length=255,
    ),
]

ImageId = Annotated[
    str,
    Field(
        description="Image ID or name from list_images.",
        min_length=1,
        max_length=512,
    ),
]

NetworkId = Annotated[
    str,
    Field(
        description="Network ID from list_networks.",
        min_length=1,
        max_length=128,
    ),
]

JobId = Annotated[
    str,
    Field(
        description="Background job ID returned by a long-running operation.",
        min_length=1,
        max_length=128,
    ),
]

Limit = Annotated[
    int,
    Field(
        description=(
            "Maximum items to return (default 50). Values above "
            "DOCKHAND_MAX_ROWS are clamped to that cap."
        ),
        ge=1,
    ),
]

Offset = Annotated[
    int,
    Field(description="Number of items to skip for pagination.", ge=0),
]

Tail = Annotated[
    int,
    Field(description="Number of trailing log lines to return (default 100).", ge=1, le=1000),
]

Since = Annotated[
    str | None,
    Field(
        description=(
            "Only return logs since this time (Unix timestamp or Docker duration, e.g. 10m)."
        ),
        max_length=64,
    ),
]

Until = Annotated[
    str | None,
    Field(
        description="Only return logs before this time (Unix timestamp or Docker duration).",
        max_length=64,
    ),
]

Confirm = Annotated[
    bool,
    Field(
        description="Must be true to perform this destructive or hard-to-reverse operation.",
    ),
]

Force = Annotated[
    bool,
    Field(description="Force the operation (Dockhand/Docker force flag)."),
]

IncludeStopped = Annotated[
    bool,
    Field(description="Include stopped containers (Dockhand 'all' query parameter)."),
]

NewContainerName = Annotated[
    str,
    Field(description="New container name.", min_length=1, max_length=128),
]

ImageRef = Annotated[
    str,
    Field(
        description="Image reference to pull, for example 'nginx:latest'.",
        min_length=1,
        max_length=512,
    ),
]

ScanAfterPull = Annotated[
    bool,
    Field(description="Run a vulnerability scan after pulling the image."),
]

ComposeContent = Annotated[
    str,
    Field(
        description="Docker Compose file content to write for the stack.",
        min_length=1,
        max_length=1_000_000,
    ),
]

RawEnvContent = Annotated[
    str | None,
    Field(
        description="Optional raw .env file content to write alongside the compose file.",
        max_length=1_000_000,
    ),
]

Start = Annotated[
    bool,
    Field(description="Deploy/start the stack after creating it."),
]

Pull = Annotated[
    bool,
    Field(description="Pull images before deploying."),
]

Build = Annotated[
    bool,
    Field(description="Build images before deploying."),
]

ForceRecreate = Annotated[
    bool,
    Field(description="Recreate containers even when their configuration is unchanged."),
]

RespectPolicy = Annotated[
    bool,
    Field(description="Run a separate compose pull that follows each service's pull_policy."),
]

PullBase = Annotated[
    bool,
    Field(description="With build, run a separate compose build --pull to refresh base images."),
]

RestartMode = Annotated[
    Literal["restart", "ordered", "recreate"],
    Field(description="Stack restart mode: restart, ordered (depends_on) or recreate."),
]

RemoveVolumes = Annotated[
    bool,
    Field(description="Also remove named volumes (irreversible data loss)."),
]

DeleteFiles = Annotated[
    bool,
    Field(description="Delete the stack's on-disk files/directory as well (default true)."),
]

Command = Annotated[
    list[str],
    Field(
        description="Command argv to execute inside the container; non-empty array of strings.",
        min_length=1,
    ),
]

ExecUser = Annotated[
    str | None,
    Field(description="Optional user (name or uid) to run the command as.", max_length=128),
]

WorkingDir = Annotated[
    str | None,
    Field(description="Optional working directory inside the container.", max_length=512),
]

ContainerIdFilter = Annotated[
    str | None,
    Field(description="Filter activity by container ID.", max_length=128),
]

ContainerNameFilter = Annotated[
    str | None,
    Field(description="Filter activity by container name.", max_length=255),
]

ActionsFilter = Annotated[
    str | None,
    Field(description="Comma-separated activity actions to include.", max_length=512),
]

LabelsFilter = Annotated[
    str | None,
    Field(description="Comma-separated labels to filter activity by.", max_length=512),
]

FromDate = Annotated[
    str | None,
    Field(description="Start of the activity date range (ISO 8601).", max_length=64),
]

ToDate = Annotated[
    str | None,
    Field(description="End of the activity date range (ISO 8601).", max_length=64),
]

__all__ = [
    "ActionsFilter",
    "Build",
    "Command",
    "ComposeContent",
    "Confirm",
    "ContainerId",
    "ContainerIdFilter",
    "ContainerNameFilter",
    "DeleteFiles",
    "EnvironmentId",
    "ExecUser",
    "Force",
    "ForceRecreate",
    "FromDate",
    "ImageId",
    "ImageRef",
    "IncludeStopped",
    "JobId",
    "LabelsFilter",
    "Limit",
    "NetworkId",
    "NewContainerName",
    "Offset",
    "OptionalEnvironmentId",
    "Pull",
    "PullBase",
    "RawEnvContent",
    "RemoveVolumes",
    "RespectPolicy",
    "RestartMode",
    "ScanAfterPull",
    "Since",
    "StackName",
    "Start",
    "Tail",
    "ToDate",
    "Until",
    "VolumeName",
    "WorkingDir",
]
