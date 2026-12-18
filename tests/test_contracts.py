"""Structural contracts: registry, docs, annotations, env and boundaries."""

from __future__ import annotations

import asyncio
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dockhand_mcp import helpers, runtime, server

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dockhand_mcp"
README = (ROOT / "README.md").read_text(encoding="utf-8", errors="replace")
ENV_EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")

EXPECTED_TOOLS = set(
    """
    create_stack
    deploy_stack
    down_stack
    exec_container
    get_container
    get_container_logs
    get_container_stats
    get_dashboard_stats
    get_environment
    get_job
    get_stack_compose
    get_stack_env_raw
    get_system_info
    health
    list_activity
    list_containers
    list_containers_stats
    list_environments
    list_images
    list_networks
    list_stacks
    list_volumes
    pause_container
    preview_stack_delete
    pull_image
    remove_container
    remove_image
    remove_network
    remove_stack
    remove_volume
    rename_container
    restart_container
    restart_stack
    start_container
    start_stack
    stop_container
    stop_stack
    unpause_container
    """.split()
)

WRITE_TOOLS = {
    "create_stack",
    "deploy_stack",
    "down_stack",
    "exec_container",
    "pause_container",
    "pull_image",
    "remove_container",
    "remove_image",
    "remove_network",
    "remove_stack",
    "remove_volume",
    "rename_container",
    "restart_container",
    "restart_stack",
    "start_container",
    "start_stack",
    "stop_container",
    "stop_stack",
    "unpause_container",
}
READ_TOOLS = EXPECTED_TOOLS - WRITE_TOOLS
DESTRUCTIVE = {
    "down_stack",
    "exec_container",
    "remove_container",
    "remove_image",
    "remove_network",
    "remove_stack",
    "remove_volume",
}
CONFIRM_TOOLS = DESTRUCTIVE
ENVELOPE = {"items", "total_count", "returned_count", "has_more", "next_offset", "query_id"}
_ENV_LITERAL = re.compile(r"DOCKHAND_[A-Z0-9_]+")
_ENV_READ = re.compile(
    r"""(?:os\.environ|env)(?:\[\s*["']([A-Za-z_][A-Za-z0-9_]*)["']|\.get\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["'])"""
)


def _tools() -> list[object]:
    helpers.register_writes()
    return asyncio.run(runtime.mcp.list_tools())


def _has_description(schema: dict) -> bool:
    if schema.get("description"):
        return True
    return any(branch.get("description") for branch in schema.get("anyOf", []))


def test_registered_tool_names_match_the_plan() -> None:
    names = {tool.name for tool in _tools()}
    assert names == EXPECTED_TOOLS


def test_write_registration_is_idempotent() -> None:
    before = len(_tools())
    helpers.register_writes()
    assert len(_tools()) == before


def test_read_only_import_registers_only_read_tools() -> None:
    code = (
        "import asyncio\n"
        "from dockhand_mcp import runtime\n"
        "print(len(asyncio.run(runtime.mcp.list_tools())))\n"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert int(result.stdout.strip()) == len(READ_TOOLS)


def test_fresh_import_defaults_to_read_only_and_blocks_writes() -> None:
    code = (
        "from dockhand_mcp import runtime\n"
        "print(runtime.READ_ONLY_MODE)\n"
        "try:\n"
        "    runtime.ensure_writes_allowed()\n"
        "except Exception as exc:\n"
        "    print(getattr(exc, 'code', type(exc).__name__))\n"
        "else:\n"
        "    print('ALLOWED')\n"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip().splitlines() == ["True", "READ_ONLY"]


def test_readme_documents_every_tool() -> None:
    documented = set(re.findall(r"^\|\s+`([a-z0-9_]+)\(", README, re.MULTILINE))
    assert documented == EXPECTED_TOOLS


def test_read_only_mode_skips_write_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[bool] = []
    monkeypatch.setattr(helpers, "register_writes", lambda: called.append(True))

    server.register_helpers(read_only=True)
    assert called == []

    server.register_helpers(read_only=False)
    assert called == [True]


def test_main_wires_read_only_and_runs_stdio(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.fakes import make_settings

    calls: dict[str, object] = {}
    settings = make_settings(read_only=True, max_rows=25)
    monkeypatch.setattr(server, "load_settings", lambda: settings)
    monkeypatch.setattr(server, "create_client", lambda _: object())
    monkeypatch.setattr(helpers, "register_writes", lambda: calls.setdefault("writes", True))
    monkeypatch.setattr(runtime.mcp, "run", lambda **kwargs: calls.setdefault("run", kwargs))

    server.main()

    assert "writes" not in calls
    assert calls["run"] == {"transport": "stdio"}
    assert runtime.get_max_rows() == 25
    assert runtime.READ_ONLY_MODE is True


def test_tool_annotations_match_their_category() -> None:
    for tool in _tools():
        annotations = tool.annotations
        assert annotations is not None, tool.name
        assert annotations.open_world_hint is True, tool.name
        if tool.name in READ_TOOLS:
            assert annotations.read_only_hint is True, tool.name
            assert annotations.destructive_hint is False, tool.name
            assert annotations.idempotent_hint is True, tool.name
        else:
            assert annotations.read_only_hint is False, tool.name
            assert annotations.idempotent_hint is False, tool.name


def test_destructive_tools_are_marked_destructive() -> None:
    for tool in _tools():
        assert tool.annotations is not None, tool.name
        assert bool(tool.annotations.destructive_hint) == (tool.name in DESTRUCTIVE), tool.name


def test_destructive_tools_require_confirm() -> None:
    for tool in _tools():
        properties = (tool.input_schema or {}).get("properties", {})
        if tool.name in CONFIRM_TOOLS:
            assert "confirm" in properties, tool.name
        else:
            assert "confirm" not in properties, tool.name


def test_tool_descriptions_are_one_line() -> None:
    for tool in _tools():
        assert tool.description, tool.name
        assert "\n" not in tool.description, tool.name


def test_no_tool_exposes_a_kwargs_string() -> None:
    for tool in _tools():
        properties = (tool.input_schema or {}).get("properties", {})
        assert "kwargs" not in properties, tool.name


def test_key_parameters_have_descriptions() -> None:
    described = {
        "environment_id",
        "container_id",
        "name",
        "image",
        "image_id",
        "network_id",
        "job_id",
        "limit",
        "offset",
        "tail",
        "confirm",
        "force",
        "compose",
        "cmd",
        "mode",
    }
    for tool in _tools():
        for name, schema in (tool.input_schema or {}).get("properties", {}).items():
            if name in described:
                assert _has_description(schema), f"{tool.name}.{name}"


def test_list_output_schemas_are_the_envelope() -> None:
    for tool in _tools():
        paginated = tool.name.startswith("list_")
        if paginated:
            assert tool.output_schema is not None, tool.name
            assert set(tool.output_schema["properties"]) == ENVELOPE, tool.name


def test_typed_output_schemas_for_deletes() -> None:
    tools = {tool.name: tool for tool in _tools()}
    for name in ("remove_container", "remove_image", "remove_volume", "remove_network"):
        assert set(tools[name].output_schema["properties"]) == {"deleted", "status"}, name


def test_server_metadata_is_exposed() -> None:
    assert runtime.mcp.name == "dockhand-mcp"
    assert runtime.mcp.title == "Dockhand"
    assert runtime.mcp.description
    assert runtime.mcp.instructions
    assert runtime.mcp.version


def test_only_client_and_runtime_import_httpx() -> None:
    importers = {
        path.name for path in SRC.rglob("*.py") if "httpx" in path.read_text(encoding="utf-8")
    }
    assert importers == {"client.py", "runtime.py"}, importers


def test_helpers_do_not_read_the_environment() -> None:
    for path in (SRC / "helpers").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text, path.name
        assert "DOCKHAND_" not in text, path.name


def test_env_contract() -> None:
    documented = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", ENV_EXAMPLE, re.MULTILINE))
    used: set[str] = set()
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used.update(_ENV_LITERAL.findall(text))
        for match in _ENV_READ.finditer(text):
            key = match.group(1) or match.group(2)
            if key and key.startswith("DOCKHAND_"):
                used.add(key)
    assert used <= documented, f"undocumented env vars: {sorted(used - documented)}"


def test_boot_check_with_env_example() -> None:
    env = dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", ENV_EXAMPLE, re.MULTILINE))
    settings = server.load_settings(env)
    assert settings.url == "https://dockhand.example.com"
    assert settings.read_only is True
    assert settings.max_rows == 100
    assert settings.user_agent.startswith("dockhand-mcp/")
    assert settings.tls_insecure is False
