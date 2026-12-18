"""dockhand-mcp entrypoint: settings, wiring, logging and stdio startup.

Configuration comes exclusively from environment variables; a single HTTP
client serves the process. Read tools register at import; write tools register
only after settings are loaded and only when the process is not read-only.
"""

from __future__ import annotations

import logging
import math
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from dockhand_mcp import runtime
from dockhand_mcp._version import __version__
from dockhand_mcp.client import Client, create_transport

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}

_DEFAULT_TIMEOUT = 30.0
_DEFAULT_MAX_ROWS = runtime.DEFAULT_MAX_ROWS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """Validated process configuration."""

    url: str
    api_token: str = field(repr=False)
    user_agent: str
    timeout: float
    tls_insecure: bool
    read_only: bool = True
    max_rows: int = _DEFAULT_MAX_ROWS


def env_bool(name: str, env: Mapping[str, str], default: bool) -> bool:
    """Parse a boolean environment variable, failing closed on bad input."""
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RuntimeError(f"Invalid boolean for {name}: {raw!r} (use true/false/1/0/yes/no/on/off)")


def _env_int(name: str, raw: str, *, minimum: int) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"Invalid {name}: {raw!r}") from None
    if value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}: {value!r}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Load and validate settings from a mapping (defaults to ``os.environ``)."""
    env = os.environ if env is None else env

    url = env.get("DOCKHAND_URL", "").strip()
    if not url:
        raise RuntimeError("DOCKHAND_URL is required")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
    except ValueError:
        raise RuntimeError("DOCKHAND_URL must be an absolute http(s) URL with a host") from None
    if parsed.scheme.lower() not in {"http", "https"} or not hostname:
        raise RuntimeError("DOCKHAND_URL must be an absolute http(s) URL with a host")
    if parsed.username is not None or parsed.password is not None:
        raise RuntimeError("DOCKHAND_URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise RuntimeError("DOCKHAND_URL must not contain a query string or fragment")

    api_token = env.get("DOCKHAND_API_TOKEN", "").strip()
    if not api_token:
        raise RuntimeError("DOCKHAND_API_TOKEN is required")
    if any(ch.isspace() for ch in api_token):
        raise RuntimeError("DOCKHAND_API_TOKEN must not contain whitespace")
    if not api_token.startswith("dh_"):
        raise RuntimeError(
            "DOCKHAND_API_TOKEN must be a Dockhand API token starting with 'dh_' "
            "(create one in Profile > API tokens)"
        )

    timeout_raw = env.get("DOCKHAND_TIMEOUT", "").strip()
    try:
        timeout = float(timeout_raw) if timeout_raw else _DEFAULT_TIMEOUT
    except ValueError:
        raise RuntimeError(f"Invalid DOCKHAND_TIMEOUT: {timeout_raw!r}") from None
    if not math.isfinite(timeout) or timeout <= 0:
        raise RuntimeError(f"DOCKHAND_TIMEOUT must be a finite positive number: {timeout_raw!r}")

    max_rows_raw = env.get("DOCKHAND_MAX_ROWS", "").strip()
    max_rows = (
        _env_int("DOCKHAND_MAX_ROWS", max_rows_raw, minimum=1)
        if max_rows_raw
        else _DEFAULT_MAX_ROWS
    )

    return Settings(
        url=url.rstrip("/"),
        api_token=api_token,
        user_agent=env.get("DOCKHAND_USER_AGENT", "").strip() or f"dockhand-mcp/{__version__}",
        timeout=timeout,
        tls_insecure=env_bool("DOCKHAND_TLS_INSECURE", env, False),
        read_only=env_bool("DOCKHAND_READ_ONLY", env, True),
        max_rows=max_rows,
    )


def create_client(settings: Settings) -> Client:
    """Build the production HTTP client from validated settings."""
    verify = not settings.tls_insecure
    return Client(
        base_url=f"{settings.url}/api",
        headers={
            "Authorization": f"Bearer {settings.api_token}",
            "User-Agent": settings.user_agent,
            "Accept": "application/json",
        },
        timeout=settings.timeout,
        verify=verify,
        transport=create_transport(verify=verify),
    )


def register_helpers(read_only: bool) -> None:
    """Apply runtime flags and register write tools unless read-only.

    Read tools register when ``dockhand_mcp.helpers`` is imported. This
    function is deliberately separate from module import so
    ``DOCKHAND_READ_ONLY`` takes effect before any write tool reaches the MCP
    registry.
    """
    runtime.set_read_only(read_only)
    if not read_only:
        from dockhand_mcp import helpers

        helpers.register_writes()


def _configure_logging() -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.addFilter(runtime._CorrelationFilter())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s [%(correlation_id)s] %(message)s",
        handlers=[handler],
        force=True,
    )


def main() -> None:
    """Wire the client and run the stdio MCP server."""
    settings = load_settings()
    runtime.set_read_only(settings.read_only)
    runtime.set_max_rows(settings.max_rows)
    _configure_logging()

    runtime.set_client(create_client(settings))
    register_helpers(settings.read_only)

    if settings.tls_insecure:
        logger.warning(
            "tls_verification_disabled",
            extra={
                "correlation_id": "init",
                "hint": "DOCKHAND_TLS_INSECURE=true; use only for a trusted self-signed host",
            },
        )
    logger.info(
        "server_start",
        extra={
            "correlation_id": "init",
            "version": __version__,
            "url": settings.url,
            "read_only": settings.read_only,
            "max_rows": settings.max_rows,
            "tls_insecure": settings.tls_insecure,
        },
    )
    runtime.mcp.run(transport="stdio")


# Importing the helper package registers every read tool (and defines the
# write-tool registration functions). It imports ``runtime``, not this module,
# so there is no import cycle.
from dockhand_mcp import helpers  # noqa: E402,F401

if __name__ == "__main__":
    main()
