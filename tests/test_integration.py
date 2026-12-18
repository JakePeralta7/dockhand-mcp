"""Live read-only checks. Skipped unless DOCKHAND_INTEGRATION=1.

Point ``DOCKHAND_URL`` and ``DOCKHAND_API_TOKEN`` at a Dockhand instance
(1.0.25+ for API tokens) and run::

    $env:DOCKHAND_INTEGRATION = "1"
    uv run pytest -q -m integration

No write tool is exercised here; write checks belong to a dedicated fixture.
"""

from __future__ import annotations

import os

import pytest

from dockhand_mcp import runtime
from dockhand_mcp.helpers import containers, resources, stacks, system
from dockhand_mcp.server import create_client, load_settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("DOCKHAND_INTEGRATION"),
        reason="set DOCKHAND_INTEGRATION=1 and DOCKHAND_URL/DOCKHAND_API_TOKEN",
    ),
]


@pytest.fixture(scope="module")
def client():
    handle = create_client(load_settings())
    runtime.set_client(handle)
    runtime.set_read_only(True)
    try:
        yield handle
    finally:
        runtime.set_client(None)
        runtime.set_read_only(True)
        handle.close()


def _assert_envelope(result: dict) -> None:
    assert isinstance(result["items"], list)
    assert result["returned_count"] == len(result["items"])
    assert isinstance(result["has_more"], bool)
    assert result["query_id"]


def test_health(client) -> None:
    payload = system.do_health(client)
    assert payload.get("status") == "ok"


def test_list_environments(client) -> None:
    result = system.do_list_environments(client, limit=5)
    _assert_envelope(result)
    assert result["total_count"] is not None


def test_first_environment_resources(client) -> None:
    envs = system.do_list_environments(client, limit=1)
    if not envs["items"]:
        pytest.skip("Dockhand instance has no environments configured")
    env_id = int(envs["items"][0]["id"])
    _assert_envelope(containers.do_list_containers(client, env_id, limit=5))
    _assert_envelope(stacks.do_list_stacks(client, env_id, limit=5))
    _assert_envelope(resources.do_list_images(client, env_id, limit=5))
    _assert_envelope(resources.do_list_volumes(client, env_id, limit=5))
    _assert_envelope(resources.do_list_networks(client, env_id, limit=5))
