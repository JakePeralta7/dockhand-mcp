"""Domain modules and the write-tool registration entry point.

Importing this package registers every **read** tool. Write tools are
registered by :func:`register_writes`, which ``server.main`` calls only after
settings are loaded and only when the process is not read-only.
"""

from __future__ import annotations

from dockhand_mcp.helpers import containers, resources, stacks, system

_MODULES = (system, containers, stacks, resources)

_writes_registered = False


def register_writes() -> None:
    """Register write tools for every domain exactly once."""
    global _writes_registered
    if _writes_registered:
        return
    for module in _MODULES:
        module.register_writes()
    _writes_registered = True


def writes_registered() -> bool:
    """Report whether write tools were registered in this process."""
    return _writes_registered


__all__ = ["register_writes", "writes_registered"]
