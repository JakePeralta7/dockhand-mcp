"""Image, volume and network helpers."""

from __future__ import annotations

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dockhand_mcp import runtime
from dockhand_mcp.helpers import resources
from tests.fakes import FakeClient, call_tool, make_response


class TestListResources:
    def test_list_images(self):
        client = FakeClient().queue(
            make_response([{"Id": "sha256:abc", "RepoTags": ["nginx:latest"]}])
        )
        result = resources.do_list_images(client, 1)
        assert result["items"][0]["Id"] == "sha256:abc"
        assert client.calls[0].path == "/images"
        assert client.calls[0].params == {"env": 1}

    def test_list_volumes(self):
        client = FakeClient().queue(make_response([{"Name": "web_data", "Driver": "local"}]))
        result = resources.do_list_volumes(client, 2)
        assert result["items"][0]["Name"] == "web_data"
        assert client.calls[0].path == "/volumes"
        assert client.calls[0].params == {"env": 2}

    def test_list_networks(self):
        client = FakeClient().queue(make_response([{"Id": "net1", "Name": "bridge"}]))
        result = resources.do_list_networks(client, 2)
        assert result["items"][0]["Name"] == "bridge"
        assert client.calls[0].path == "/networks"
        assert client.calls[0].params == {"env": 2}


class TestResourceWrites:
    def test_pull_image_body(self):
        client = FakeClient().queue(make_response({"success": True, "output": "pulled"}))
        result = resources.do_pull_image(client, 1, "nginx:latest", scan_after_pull=True)
        assert result["success"] is True
        assert client.calls[0].method == "POST"
        assert client.calls[0].path == "/images/pull"
        assert client.calls[0].params == {"env": 1}
        assert client.calls[0].json == {"image": "nginx:latest", "scanAfterPull": True}

    def test_remove_image_encodes_id_and_force(self):
        client = FakeClient().queue(make_response({"success": True}))
        result = resources.do_remove_image(client, 1, "sha256:abc", force=True)
        assert result == {"deleted": True, "status": 200}
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/images/sha256%3Aabc"
        assert client.calls[0].params == {"env": 1, "force": "true"}

    def test_remove_image_without_force(self):
        client = FakeClient().queue(make_response({"success": True}))
        resources.do_remove_image(client, 1, "sha256:abc")
        assert client.calls[0].params == {"env": 1}

    def test_remove_volume_path(self):
        client = FakeClient().queue(make_response({"success": True}))
        result = resources.do_remove_volume(client, 1, "web_data", force=True)
        assert result == {"deleted": True, "status": 200}
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/volumes/web_data"
        assert client.calls[0].params == {"env": 1, "force": "true"}

    def test_remove_network_path(self):
        client = FakeClient().queue(make_response({"success": True}))
        result = resources.do_remove_network(client, 1, "net1")
        assert result == {"deleted": True, "status": 200}
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/networks/net1"
        assert client.calls[0].params == {"env": 1}

    @pytest.mark.parametrize(
        "tool,args",
        [
            ("remove_image", {"environment_id": 1, "image_id": "sha256:abc"}),
            ("remove_volume", {"environment_id": 1, "name": "web_data"}),
            ("remove_network", {"environment_id": 1, "network_id": "net1"}),
        ],
    )
    def test_resource_deletes_require_confirm(self, tool, args):
        client = FakeClient()
        runtime.set_client(client)
        with pytest.raises(ToolError) as caught:
            call_tool(tool, args)
        assert "CONFIRMATION_REQUIRED" in str(caught.value)
        assert client.calls == []

    def test_remove_volume_with_confirm_calls_api(self):
        client = FakeClient().queue(make_response({"success": True}))
        runtime.set_client(client)
        call_tool(
            "remove_volume",
            {"environment_id": 1, "name": "web_data", "confirm": True},
        )
        assert client.calls[0].method == "DELETE"
        assert client.calls[0].path == "/volumes/web_data"
