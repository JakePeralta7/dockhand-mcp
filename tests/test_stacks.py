"""Compose stack read and lifecycle helpers."""

from __future__ import annotations

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dockhand_mcp import runtime
from dockhand_mcp.helpers import stacks
from dockhand_mcp.runtime import DockhandMcpError
from tests.fakes import FakeClient, call_tool, make_response


class TestStackReads:
    def test_list_stacks_envelope(self):
        client = FakeClient().queue(
            make_response({"stacks": [{"name": "web", "status": "running"}]})
        )
        result = stacks.do_list_stacks(client, 1)
        assert result["items"] == [{"name": "web", "status": "running"}]
        assert result["total_count"] == 1
        assert client.calls[0].path == "/stacks"
        assert client.calls[0].params == {"env": 1}

    def test_list_stacks_accepts_bare_array(self):
        client = FakeClient().queue(make_response([{"name": "web"}]))
        result = stacks.do_list_stacks(client, 1)
        assert result["items"][0]["name"] == "web"

    def test_get_stack_compose_path(self):
        client = FakeClient().queue(
            make_response({"compose": "services: {}", "composePath": "/opt/stacks/web"})
        )
        result = stacks.do_get_stack_compose(client, 1, "web")
        assert result["compose"] == "services: {}"
        assert client.calls[0].path == "/stacks/web/compose"
        assert client.calls[0].params == {"env": 1}

    def test_get_stack_env_raw_path(self):
        client = FakeClient().queue(make_response({"content": "FOO=bar\n"}))
        result = stacks.do_get_stack_env_raw(client, 1, "web")
        assert result == {"content": "FOO=bar\n"}
        assert client.calls[0].path == "/stacks/web/env/raw"
        assert client.calls[0].params == {"env": 1}

    def test_preview_stack_delete_path(self):
        client = FakeClient().queue(
            make_response(
                {"stackName": "web", "namedVolumes": ["web_data"], "canDeleteFiles": True}
            )
        )
        result = stacks.do_preview_stack_delete(client, 1, "web")
        assert result["namedVolumes"] == ["web_data"]
        assert client.calls[0].path == "/stacks/web/delete-preview"
        assert client.calls[0].params == {"env": 1}


class TestStackWrites:
    def test_create_stack_body(self):
        client = FakeClient().queue(make_response({"success": True, "output": "created"}))
        result = stacks.do_create_stack(
            client,
            1,
            "web",
            "services:\n  web:\n    image: nginx\n",
            raw_env_content="FOO=bar\n",
            start=True,
            pull=True,
            build=False,
            force_recreate=True,
        )
        assert result["success"] is True
        assert client.calls[0].method == "POST"
        assert client.calls[0].path == "/stacks"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json == {
            "name": "web",
            "compose": "services:\n  web:\n    image: nginx\n",
            "rawEnvContent": "FOO=bar\n",
            "start": True,
            "pull": True,
            "build": False,
            "forceRecreate": True,
        }

    def test_create_stack_omits_empty_env_file(self):
        client = FakeClient().queue(make_response({"success": True}))
        stacks.do_create_stack(client, 1, "web", "services: {}")
        assert "rawEnvContent" not in client.calls[0].json
        assert client.calls[0].json["start"] is True

    def test_start_and_stop_stack_no_body(self):
        client = FakeClient().queue(
            make_response({"success": True, "output": "started"}),
            make_response({"success": True, "output": "stopped"}),
        )
        stacks.do_start_stack(client, 1, "web")
        stacks.do_stop_stack(client, 1, "web")
        assert client.calls[0].path == "/stacks/web/start"
        assert client.calls[0].json is None
        assert client.calls[1].path == "/stacks/web/stop"
        assert client.calls[1].json is None

    def test_restart_stack_mode(self):
        client = FakeClient().queue(make_response({"success": True}))
        stacks.do_restart_stack(client, 1, "web", mode="ordered")
        assert client.calls[0].path == "/stacks/web/restart"
        assert client.calls[0].params == {"env": 1, "mode": "ordered"}

    def test_restart_stack_rejects_invalid_mode(self):
        client = FakeClient()
        with pytest.raises(DockhandMcpError) as caught:
            stacks.do_restart_stack(client, 1, "web", mode="bogus")  # type: ignore[arg-type]
        assert caught.value.code == "INVALID_INPUT"

    def test_deploy_stack_body(self):
        client = FakeClient().queue(make_response({"success": True, "output": "deployed"}))
        stacks.do_deploy_stack(
            client,
            1,
            "web",
            pull=True,
            respect_pull_policy=True,
            build=True,
            pull_base=True,
            force_recreate=True,
        )
        assert client.calls[0].path == "/stacks/web/deploy"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json == {
            "pull": True,
            "respectPullPolicy": True,
            "build": True,
            "pullBase": True,
            "forceRecreate": True,
        }

    def test_down_stack_body(self):
        client = FakeClient().queue(make_response({"success": True}))
        stacks.do_down_stack(client, 1, "web", remove_volumes=True)
        assert client.calls[0].path == "/stacks/web/down"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json == {"removeVolumes": True}

    def test_remove_stack_defaults_files_true(self):
        client = FakeClient().queue(make_response({"success": True}))
        result = stacks.do_remove_stack(client, 1, "web")
        assert result == {"success": True}
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/stacks/web"
        assert client.calls[0].params == {"env": 1, "files": "true"}

    def test_remove_stack_all_flags(self):
        client = FakeClient().queue(
            make_response({"success": True, "warning": "compose down failed"})
        )
        result = stacks.do_remove_stack(client, 1, "web", force=True, volumes=True, files=False)
        assert result["warning"] == "compose down failed"
        assert client.calls[0].params == {
            "env": 1,
            "files": "false",
            "force": "true",
            "volumes": "true",
        }

    def test_down_stack_requires_confirm(self):
        client = FakeClient()
        runtime.set_client(client)
        with pytest.raises(ToolError) as caught:
            call_tool("down_stack", {"environment_id": 1, "name": "web"})
        assert "CONFIRMATION_REQUIRED" in str(caught.value)
        assert client.calls == []

    def test_down_stack_with_confirm_calls_api(self):
        client = FakeClient().queue(make_response({"success": True}))
        runtime.set_client(client)
        call_tool(
            "down_stack",
            {"environment_id": 1, "name": "web", "remove_volumes": True, "confirm": True},
        )
        assert client.calls[0].path == "/stacks/web/down"
        assert client.calls[0].json == {"removeVolumes": True}

    def test_remove_stack_requires_confirm(self):
        client = FakeClient()
        runtime.set_client(client)
        with pytest.raises(ToolError) as caught:
            call_tool("remove_stack", {"environment_id": 1, "name": "web"})
        assert "CONFIRMATION_REQUIRED" in str(caught.value)
        assert client.calls == []

    def test_remove_stack_with_confirm_calls_api(self):
        client = FakeClient().queue(make_response({"success": True}))
        runtime.set_client(client)
        call_tool(
            "remove_stack",
            {"environment_id": 1, "name": "web", "confirm": True},
        )
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/stacks/web"

    def test_deploy_stack_waits_with_accept_json_default(self):
        client = FakeClient().queue(make_response({"success": True, "output": "ok"}))
        runtime.set_client(client)
        call_tool("deploy_stack", {"environment_id": 1, "name": "web"})
        assert client.calls[0].path == "/stacks/web/deploy"
