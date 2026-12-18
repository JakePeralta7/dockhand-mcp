"""Runtime behaviour: coded errors, redaction, correlation and gates."""

from __future__ import annotations

import logging

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dockhand_mcp import runtime
from dockhand_mcp.runtime import DockhandMcpError
from tests.fakes import FakeClient, call_tool, make_response


def test_error_carries_code_and_is_a_tool_error() -> None:
    error = DockhandMcpError("NOT_FOUND", "missing")
    assert isinstance(error, ToolError)
    assert error.code == "NOT_FOUND"
    assert error.message == "missing"
    assert str(error) == "NOT_FOUND: missing"


def test_http_status_maps_to_a_code_and_keeps_the_message() -> None:
    runtime.set_client(
        FakeClient([make_response({"error": "container does not exist"}, status=404)])
    )
    with pytest.raises(ToolError) as caught:
        call_tool("get_container", {"environment_id": 1, "container_id": "abc"})
    assert "NOT_FOUND" in str(caught.value)
    assert "container does not exist" in str(caught.value)


def test_http_auth_failure_maps_to_auth_failed() -> None:
    runtime.set_client(FakeClient([make_response({"error": "bad token"}, status=401)]))
    with pytest.raises(ToolError) as caught:
        call_tool("list_environments", {})
    assert "AUTH_FAILED" in str(caught.value)


def test_http_conflict_maps_to_conflict() -> None:
    runtime.set_client(FakeClient([make_response({"error": "dockhand container"}, status=409)]))
    with pytest.raises(ToolError) as caught:
        call_tool("get_environment", {"environment_id": 1})
    assert "CONFLICT" in str(caught.value)


def test_http_server_error_maps_to_upstream_error() -> None:
    runtime.set_client(FakeClient([make_response({"error": "boom"}, status=500)]))
    with pytest.raises(ToolError) as caught:
        call_tool("health", {})
    assert "UPSTREAM_ERROR" in str(caught.value)


def test_value_error_is_wrapped() -> None:
    @runtime.dockhand_errors
    def fails() -> None:
        raise ValueError("bad limit")

    with pytest.raises(DockhandMcpError) as caught:
        fails()
    assert caught.value.code == "INVALID_INPUT"
    assert "bad limit" in str(caught.value)


def test_transport_error_is_wrapped() -> None:
    @runtime.dockhand_errors
    def fails() -> None:
        raise httpx.ConnectError("connection refused")

    with pytest.raises(DockhandMcpError) as caught:
        fails()
    assert caught.value.code == "UPSTREAM_ERROR"


def test_anticipated_error_is_preserved() -> None:
    sentinel = runtime.DockhandMcpError("CONFIRMATION_REQUIRED", "nope")

    @runtime.dockhand_errors
    def fails() -> None:
        raise sentinel

    with pytest.raises(DockhandMcpError) as caught:
        fails()
    assert caught.value is sentinel


def test_require_confirm() -> None:
    runtime.require_confirm(True, "remove_container")
    with pytest.raises(DockhandMcpError) as caught:
        runtime.require_confirm(False, "remove_container")
    assert caught.value.code == "CONFIRMATION_REQUIRED"
    assert "confirm=true" in str(caught.value)


def test_correlation_id_is_set_during_call_and_reset_after() -> None:
    @runtime.dockhand_errors
    def current() -> str | None:
        return runtime.get_correlation_id()

    cid = current()
    assert cid is not None
    assert len(cid) == 12
    assert runtime.get_correlation_id() is None


def test_sensitive_arguments_are_redacted(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="dockhand_mcp.runtime")

    @runtime.dockhand_errors
    def tool(
        name: str,
        api_token: str,
        content: str,
        compose: str,
        raw_env_content: str,
        cmd: list[str],
    ) -> str:
        return "ok"

    assert tool("web", "dh_secret", "file contents", "services: {}", "FOO=bar", ["env"]) == "ok"
    safe_args = next(record.safe_args for record in caplog.records if hasattr(record, "safe_args"))
    assert safe_args["name"] == "web"
    assert safe_args["api_token"] == "[REDACTED]"
    assert safe_args["content"] == "[REDACTED]"
    assert safe_args["compose"] == "[REDACTED]"
    assert safe_args["raw_env_content"] == "[REDACTED]"
    assert safe_args["cmd"] == "[REDACTED]"
    assert "dh_secret" not in str(safe_args)


def test_safe_message_redacts_credentials_but_keeps_short_names() -> None:
    text = runtime.safe_message(
        RuntimeError(
            "failed password=hunter2 for 'src/main.py' at https://u:p@host "
            "with Bearer dh_abcdefghijklmnop"
        )
    )
    assert "hunter2" not in text
    assert "u:p@" not in text
    assert "dh_abcdefghijklmnop" not in text
    assert "'src/main.py'" in text


def test_correlation_filter_fills_missing_field() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "msg", (), None)
    assert runtime._CorrelationFilter().filter(record) is True
    assert record.correlation_id == "init"


def test_ensure_writes_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime.set_read_only(False)
    runtime.ensure_writes_allowed()

    runtime.set_read_only(True)
    with pytest.raises(DockhandMcpError) as caught:
        runtime.ensure_writes_allowed()
    assert caught.value.code == "READ_ONLY"


def test_get_client_fails_closed() -> None:
    runtime.set_client(None)
    with pytest.raises(DockhandMcpError) as caught:
        runtime.get_client()
    assert caught.value.code == "CONFIG_ERROR"


def test_schema_validation_is_reported_as_a_tool_error() -> None:
    runtime.set_client(FakeClient())
    with pytest.raises(ToolError) as caught:
        call_tool("get_environment", {"environment_id": 0})
    assert "Error executing tool get_environment" in str(caught.value)
