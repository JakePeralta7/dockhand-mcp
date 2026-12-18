"""dockhand-mcp: an MCP server (stdio) for the Dockhand REST API."""

from __future__ import annotations

from dockhand_mcp._version import __version__
from dockhand_mcp.server import main

__all__ = ["__version__", "main"]
