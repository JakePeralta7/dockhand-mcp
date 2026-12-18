"""Container read and lifecycle helpers."""

from __future__ import annotations

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dockhand_mcp import runtime
from dockhand_mcp.helpers import containers
from dockhand_mcp.runtime import DockhandMcpError
from tests.fakes import FakeClient, call_tool, make_response


class TestContainerReads:
    def test_list_containers_passes_env_and_all(self):
        client = FakeClient().queue(make_response([{"id": "a", "name": "web"}]))
        result = containers.do_list_containers(client, 1, include_stopped=False)
        assert result["items"] == [{"id": "a", "name": "web"}]
        assert client.calls[0].path == "/containers"
        assert client.calls[0].params == {"env": 1, "all": "false"}

    def test_list_containers_includes_stopped_by_default(self):
        client = FakeClient().queue(make_response([]))
        containers.do_list_containers(client, 2)
        assert client.calls[0].params == {"env": 2, "all": "true"}

    def test_get_container_path_and_env(self):
        client = FakeClient().queue(make_response({"Id": "abc", "Name": "/web"}))
        result = containers.do_get_container(client, 1, "abc")
        assert result["Id"] == "abc"
        assert client.calls[0].path == "/containers/abc"
        assert client.calls[0].params == {"env": 1}

    def test_get_container_logs_params(self):
        client = FakeClient().queue(make_response({"logs": "hello\n"}))
        result = containers.do_get_container_logs(
            client, 1, "abc", tail=50, since="10m", until="5m"
        )
        assert result == {"logs": "hello\n"}
        assert client.calls[0].path == "/containers/abc/logs"
        assert client.calls[0].params == {
            "env": 1,
            "tail": 50,
            "since": "10m",
            "until": "5m",
        }

    @pytest.mark.parametrize("tail", [0, 1001])
    def test_get_container_logs_validates_tail(self, tail):
        client = FakeClient()
        with pytest.raises(DockhandMcpError) as caught:
            containers.do_get_container_logs(client, 1, "abc", tail=tail)
        assert caught.value.code == "INVALID_INPUT"
        assert client.calls == []

    def test_get_container_stats_path(self):
        client = FakeClient().queue(make_response({"cpuPercent": 1.5}))
        result = containers.do_get_container_stats(client, 1, "abc")
        assert result["cpuPercent"] == 1.5
        assert client.calls[0].path == "/containers/abc/stats"
        assert client.calls[0].params == {"env": 1}

    def test_list_containers_stats_path(self):
        client = FakeClient().queue(make_response([{"name": "web", "stack": "app"}]))
        result = containers.do_list_containers_stats(client, 1)
        assert result["items"][0]["stack"] == "app"
        assert client.calls[0].path == "/containers/stats"
        assert client.calls[0].params == {"env": 1}


class TestContainerWrites:
    @pytest.mark.parametrize("action", ["start", "stop", "restart", "pause", "unpause"])
    def test_container_actions(self, action):
        client = FakeClient().queue(make_response({"success": True}))
        result = containers.do_container_action(client, 1, "abc", action)
        assert result == {"success": True}
        assert client.calls[0].method == "POST"
        assert client.calls[0].path == f"/containers/abc/{action}"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json is None

    def test_rejects_unknown_action(self):
        client = FakeClient()
        with pytest.raises(DockhandMcpError) as caught:
            containers.do_container_action(client, 1, "abc", "kill")
        assert caught.value.code == "INVALID_INPUT"

    def test_rename_container_body(self):
        client = FakeClient().queue(make_response({"success": True}))
        containers.do_rename_container(client, 1, "abc", "new-name")
        assert client.calls[0].path == "/containers/abc/rename"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json == {"name": "new-name"}

    def test_remove_container_force(self):
        client = FakeClient().queue(make_response({"success": True}))
        result = containers.do_remove_container(client, 1, "abc", force=True)
        assert result == {"deleted": True, "status": 200}
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/containers/abc"
        assert client.calls[0].params == {"env": 1, "force": "true"}

    def test_remove_container_without_force_omits_param(self):
        client = FakeClient().queue(make_response({"success": True}))
        containers.do_remove_container(client, 1, "abc")
        assert client.calls[0].params == {"env": 1}

    def test_exec_container_uses_env_id_and_body(self):
        client = FakeClient().queue(make_response({"stdout": "hi\n", "stderr": "", "exitCode": 0}))
        result = containers.do_exec_container(
            client, 1, "abc", ["sh", "-c", "echo hi"], user="root", working_dir="/app"
        )
        assert result["exitCode"] == 0
        assert client.calls[0].method == "POST"
        assert client.calls[0].path == "/containers/abc/exec/run"
        assert client.calls[0].params == {"envId": 1}
        assert client.calls[0].json == {
            "cmd": ["sh", "-c", "echo hi"],
            "user": "root",
            "workingDir": "/app",
        }

    def test_exec_container_rejects_empty_cmd(self):
        client = FakeClient()
        with pytest.raises(DockhandMcpError) as caught:
            containers.do_exec_container(client, 1, "abc", [])
        assert caught.value.code == "INVALID_INPUT"

    def test_remove_container_requires_confirm(self):
        client = FakeClient()
        runtime.set_client(client)
        with pytest.raises(ToolError) as caught:
            call_tool("remove_container", {"environment_id": 1, "container_id": "abc"})
        assert "CONFIRMATION_REQUIRED" in str(caught.value)
        assert client.calls == []

    def test_remove_container_with_confirm_calls_api(self):
        client = FakeClient().queue(make_response({"success": True}))
        runtime.set_client(client)
        call_tool(
            "remove_container",
            {"environment_id": 1, "container_id": "abc", "confirm": True},
        )
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/containers/abc"

    def test_exec_container_requires_confirm(self):
        client = FakeClient()
        runtime.set_client(client)
        with pytest.raises(ToolError) as caught:
            call_tool(
                "exec_container",
                {"environment_id": 1, "container_id": "abc", "cmd": ["id"]},
            )
        assert "CONFIRMATION_REQUIRED" in str(caught.value)
        assert client.calls == []

    def test_exec_container_with_confirm_calls_api(self):
        client = FakeClient().queue(
            make_response({"stdout": "uid=0\n", "stderr": "", "exitCode": 0})
        )
        runtime.set_client(client)
        call_tool(
            "exec_container",
            {"environment_id": 1, "container_id": "abc", "cmd": ["id"], "confirm": True},
        )
        assert client.calls[0].params == {"envId": 1}
        assert client.calls[0].json == {"cmd": ["id"]}

    def test_write_tools_are_absent_when_read_only(self):
        code = (
            "import asyncio\n"
            "from dockhand_mcp import runtime\n"
            "names = {t.name for t in asyncio.run(runtime.mcp.list_tools())}\n"
            "print('start_container' in names, 'remove_container' in names)\n"
        )
        import subprocess
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.strip() == "False False"
