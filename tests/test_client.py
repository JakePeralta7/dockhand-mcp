"""HTTP seam: client construction, request routing and pagination envelopes."""

from __future__ import annotations

import httpx
import pytest
import respx

import dockhand_mcp.server as server
from dockhand_mcp import runtime
from dockhand_mcp.client import (
    extract_rows,
    get_json,
    json_body,
    list_page,
    path_segment,
    request,
    validate_page,
)
from dockhand_mcp.runtime import DockhandMcpError
from tests.fakes import FakeClient, make_response, make_settings


class TestCreateClient:
    def test_tls_insecure_is_forwarded_to_the_transport(self, monkeypatch):
        transport_calls: dict[str, object] = {}
        client_calls: dict[str, object] = {}

        def fake_transport(*, verify=True, limits=None):
            transport_calls["verify"] = verify
            return object()

        class FakeHttpClient:
            def __init__(self, **kwargs):
                client_calls.update(kwargs)

        monkeypatch.setattr(server, "create_transport", fake_transport)
        monkeypatch.setattr(server, "Client", FakeHttpClient)

        server.create_client(make_settings(tls_insecure=True))

        assert transport_calls["verify"] is False
        assert client_calls["verify"] is False
        assert client_calls["base_url"] == "https://dockhand.invalid/api"
        headers = client_calls["headers"]
        assert headers["Authorization"] == "Bearer dh_test_token_1234567890"
        assert headers["Accept"] == "application/json"

    def test_secure_default(self, monkeypatch):
        transport_calls: dict[str, object] = {}

        def fake_transport(*, verify=True, limits=None):
            transport_calls["verify"] = verify
            return object()

        monkeypatch.setattr(server, "create_transport", fake_transport)
        monkeypatch.setattr(server, "Client", lambda **kwargs: object())

        server.create_client(make_settings())

        assert transport_calls["verify"] is True


class TestRequest:
    @respx.mock
    def test_request_joins_api_path(self):
        route = respx.get("https://dockhand.invalid/api/containers").respond(json=[])
        client = httpx.Client(base_url="https://dockhand.invalid/api")
        request(client, "GET", "containers")
        assert route.called
        assert route.calls[0].request.url.path == "/api/containers"

    @respx.mock
    def test_request_forwards_params_json_and_headers(self):
        route = respx.post("https://dockhand.invalid/api/stacks").respond(json={})
        client = httpx.Client(base_url="https://dockhand.invalid/api")
        request(
            client,
            "POST",
            "/stacks",
            params={"env": 2},
            json={"name": "web"},
            headers={"Accept": "application/json"},
        )
        assert route.called
        assert dict(route.calls[0].request.url.params) == {"env": "2"}
        assert route.calls[0].request.content == b'{"name":"web"}'
        assert route.calls[0].request.headers["accept"] == "application/json"

    @respx.mock
    def test_request_raises_on_non_2xx(self):
        respx.get("https://dockhand.invalid/api/containers").respond(
            status_code=404, text="Not Found"
        )
        client = httpx.Client(base_url="https://dockhand.invalid/api")
        with pytest.raises(httpx.HTTPStatusError):
            request(client, "GET", "/containers")

    @respx.mock
    def test_write_is_blocked_in_read_only_mode(self):
        client = httpx.Client(base_url="https://dockhand.invalid/api")
        runtime.set_read_only(True)
        with pytest.raises(DockhandMcpError) as caught:
            request(client, "POST", "/containers/abc/start", params={"env": 1})
        assert caught.value.code == "READ_ONLY"

    def test_non_json_get_raises_bad_response(self):
        client = FakeClient().queue(
            make_response(text="<html>login</html>", headers={"content-type": "text/html"})
        )
        with pytest.raises(DockhandMcpError) as caught:
            get_json(client, "/containers")
        assert caught.value.code == "BAD_RESPONSE"


class TestJsonBody:
    def test_empty_body_becomes_success(self):
        resp = make_response(status=204, text="")
        assert json_body(resp) == {"success": True, "status": 204}

    def test_json_object_is_returned(self):
        resp = make_response({"success": True, "output": "ok"})
        assert json_body(resp) == {"success": True, "output": "ok"}

    def test_json_array_is_wrapped(self):
        resp = make_response([{"id": 1}])
        assert json_body(resp) == {"items": [{"id": 1}], "status": 200}

    def test_plain_text_becomes_output(self):
        resp = make_response(text="deployed", headers={"content-type": "text/plain"})
        assert json_body(resp) == {"success": True, "status": 200, "output": "deployed"}

    def test_sse_stream_keeps_final_result_event(self):
        body = (
            'event: progress\ndata: {"message": "pulling"}\n\n'
            'event: result\ndata: {"success": true, "output": "done"}\n\n'
        )
        resp = make_response(text=body, headers={"content-type": "text/event-stream"})
        assert json_body(resp) == {"success": True, "output": "done"}

    def test_sse_stream_with_only_progress_returns_last_data(self):
        body = 'event: progress\ndata: {"message": "step 1"}\n\n'
        resp = make_response(text=body, headers={"content-type": "text/event-stream"})
        assert json_body(resp) == {"message": "step 1"}


class TestListPage:
    def test_slices_array_and_sets_envelope(self):
        client = FakeClient().queue(make_response([{"Name": "a"}, {"Name": "b"}, {"Name": "c"}]))
        result = list_page(client, "/volumes", params={"env": 1}, offset=1, limit=1)

        assert client.calls[0].path == "/volumes"
        assert client.calls[0].params == {"env": 1}
        assert result["items"] == [{"Name": "b"}]
        assert result["total_count"] == 3
        assert result["returned_count"] == 1
        assert result["has_more"] is True
        assert result["next_offset"] == 2
        assert result["query_id"]

    def test_last_page_has_no_next_offset(self):
        client = FakeClient().queue(make_response([{"Name": "a"}, {"Name": "b"}]))
        result = list_page(client, "/volumes", limit=5)
        assert result["has_more"] is False
        assert result["next_offset"] is None

    def test_limit_is_clamped_to_max_rows(self):
        runtime.set_max_rows(2)
        client = FakeClient().queue(make_response([{"id": i} for i in range(5)]))
        result = list_page(client, "/containers", offset=0, limit=50)
        assert result["returned_count"] == 2
        assert result["has_more"] is True
        assert result["next_offset"] == 2

    def test_dict_envelope_with_items_key(self):
        client = FakeClient().queue(make_response({"stacks": [{"name": "web"}]}))
        result = list_page(client, "/stacks", items_key="stacks")
        assert result["items"] == [{"name": "web"}]
        assert result["total_count"] == 1

    def test_unexpected_shape_raises_bad_response(self):
        client = FakeClient().queue(make_response({"nope": 1}))
        with pytest.raises(DockhandMcpError) as caught:
            list_page(client, "/stacks")
        assert caught.value.code == "BAD_RESPONSE"


class TestPagingAndPaths:
    def test_limit_is_clamped_to_max_rows(self):
        runtime.set_max_rows(2)
        assert validate_page(0, 50) == (0, 2)

    @pytest.mark.parametrize("offset,limit", [(-1, 10), (0, 0), (0, -5)])
    def test_invalid_paging_raises(self, offset, limit):
        with pytest.raises(ValueError):
            validate_page(offset, limit)

    @pytest.mark.parametrize("value", ["", "  ", ".", "..", "a/b", "a\\b", "a?b", "a#b", "a\nb"])
    def test_path_segment_rejects_unsafe_values(self, value):
        with pytest.raises(ValueError):
            path_segment(value, "name")

    def test_path_segment_encodes_reserved_characters(self):
        assert path_segment("sha256:abc", "image_id") == "sha256%3Aabc"
        assert path_segment("my stack", "name") == "my%20stack"

    def test_extract_rows_rejects_scalar(self):
        with pytest.raises(DockhandMcpError) as caught:
            extract_rows("nope")
        assert caught.value.code == "BAD_RESPONSE"
