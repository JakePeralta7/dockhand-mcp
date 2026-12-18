"""System, environment, dashboard, activity and job helpers."""

from __future__ import annotations

import pytest

from dockhand_mcp import runtime
from dockhand_mcp.helpers import system
from dockhand_mcp.runtime import DockhandMcpError
from tests.fakes import FakeClient, make_response


class TestHealth:
    def test_health_returns_payload(self):
        client = FakeClient().queue(
            make_response({"status": "ok", "timestamp": "2026-01-01T00:00:00Z"})
        )
        result = system.do_health(client)
        assert result["status"] == "ok"
        assert client.calls[0].method == "GET"
        assert client.calls[0].path == "/health"

    def test_health_rejects_non_object(self):
        client = FakeClient().queue(make_response(["ok"]))
        with pytest.raises(DockhandMcpError) as caught:
            system.do_health(client)
        assert caught.value.code == "BAD_RESPONSE"


class TestEnvironments:
    def test_list_environments_envelope(self):
        client = FakeClient().queue(
            make_response([{"id": 1, "name": "local"}, {"id": 2, "name": "remote"}])
        )
        result = system.do_list_environments(client, limit=1)
        assert result["items"] == [{"id": 1, "name": "local"}]
        assert result["total_count"] == 2
        assert result["has_more"] is True
        assert result["next_offset"] == 1

    def test_get_environment_path(self):
        client = FakeClient().queue(make_response({"id": 3, "name": "nas"}))
        result = system.do_get_environment(client, 3)
        assert result["name"] == "nas"
        assert client.calls[0].path == "/environments/3"


class TestSystemInfo:
    def test_get_system_info_passes_env(self):
        client = FakeClient().queue(make_response({"stats": {"containers": {"total": 2}}}))
        result = system.do_get_system_info(client, 2)
        assert result["stats"]["containers"]["total"] == 2
        assert client.calls[0].path == "/system"
        assert client.calls[0].params == {"env": 2}


class TestDashboardStats:
    def test_without_env_normalizes_array(self):
        client = FakeClient().queue(make_response([{"id": 1}, {"id": 2}]))
        result = system.do_get_dashboard_stats(client)
        assert result["environments"] == [{"id": 1}, {"id": 2}]
        assert client.calls[0].params is None
        assert result["query_id"]

    def test_with_env_wraps_single_object(self):
        client = FakeClient().queue(make_response({"id": 1, "online": True}))
        result = system.do_get_dashboard_stats(client, 1)
        assert result["environments"] == [{"id": 1, "online": True}]
        assert client.calls[0].params == {"env": 1}

    def test_rejects_unexpected_shape(self):
        client = FakeClient().queue(make_response("nope"))
        with pytest.raises(DockhandMcpError) as caught:
            system.do_get_dashboard_stats(client)
        assert caught.value.code == "BAD_RESPONSE"


class TestActivity:
    def test_activity_filters_and_envelope(self):
        client = FakeClient().queue(
            make_response(
                {
                    "events": [{"id": 1}, {"id": 2}],
                    "total": 5,
                    "limit": 2,
                    "offset": 0,
                }
            )
        )
        result = system.do_list_activity(
            client,
            environment_id=1,
            container_id="abc",
            container_name="web",
            actions="start,stop",
            labels="env=prod",
            from_date="2026-01-01",
            to_date="2026-01-02",
            offset=0,
            limit=2,
        )
        assert result["items"] == [{"id": 1}, {"id": 2}]
        assert result["total_count"] == 5
        assert result["has_more"] is True
        assert result["next_offset"] == 2
        assert client.calls[0].path == "/activity"
        assert client.calls[0].params == {
            "limit": 2,
            "offset": 0,
            "environmentId": 1,
            "containerId": "abc",
            "containerName": "web",
            "actions": "start,stop",
            "labels": "env=prod",
            "fromDate": "2026-01-01",
            "toDate": "2026-01-02",
        }

    def test_activity_clamps_limit(self):
        runtime.set_max_rows(1)
        client = FakeClient().queue(make_response({"events": [{"id": 1}, {"id": 2}], "total": 2}))
        result = system.do_list_activity(client, limit=50)
        assert client.calls[0].params == {"limit": 1, "offset": 0}
        assert result["returned_count"] == 1
        assert result["has_more"] is True

    def test_activity_rejects_non_object(self):
        client = FakeClient().queue(make_response([]))
        with pytest.raises(DockhandMcpError) as caught:
            system.do_list_activity(client)
        assert caught.value.code == "BAD_RESPONSE"


class TestJob:
    def test_get_job_encodes_path(self):
        client = FakeClient().queue(make_response({"id": "job-1", "status": "completed"}))
        result = system.do_get_job(client, "job-1")
        assert result["status"] == "completed"
        assert client.calls[0].path == "/jobs/job-1"
