# AGENTS.md

Guidance for AI agents working on the dockhand-mcp codebase.

## Purpose

An MCP server (stdio) for the Dockhand Docker management REST API: environments,
containers, logs/stats, Compose stacks, images, volumes, networks, activity and
gated lifecycle writes. Configuration is via environment variables only; see
`README.md` and `docs/research.md`.

## Commands and verification tiers

- Install: `uv sync --group dev` (Python >= 3.14; creates `.venv`).
- `check` (edit loop): `uv run ruff check .` then `uv run ruff format --check .`
  then `uv run mypy src`.
- `check:commit`: the above plus `uv run pytest -q`.
- Narrow loop: `uv run pytest tests/test_contracts.py -q` after changing a tool
  signature, env var, or module boundary.
- Run: `uv run python -m dockhand_mcp` with `DOCKHAND_URL` and
  `DOCKHAND_API_TOKEN`. Logs go to stderr; stdout is MCP stdio only.
- Build image: `docker build -t dockhand-mcp:dev .`.
- Live read-only checks: set `DOCKHAND_INTEGRATION=1` plus `DOCKHAND_URL` and
  `DOCKHAND_API_TOKEN`, then `uv run pytest -q -m integration`.
- The dev shell is Windows PowerShell; prefer temp `.py` files over inline
  `python -c "..."` to avoid quoting problems.

## Layout / architecture

- `src/dockhand_mcp/runtime.py` -- the single `MCPServer`, injected HTTP
  client, `ContextVar` correlation ID, tool annotations (`READ_ONLY`,
  `WRITE_SAFE`, `WRITE_DESTRUCTIVE`), `DockhandMcpError`, `require_confirm`,
  `ensure_writes_allowed`, log-safe argument/error helpers, and the
  `dockhand_errors` decorator. Helpers import this module; it imports no
  helpers, so there is no cycle.
- `src/dockhand_mcp/server.py` -- `load_settings(env)` -> frozen `Settings` ->
  `create_client` -> stderr logging -> `register_helpers(read_only)` ->
  `mcp.run(transport="stdio")`. `api_token` is `field(repr=False)`.
- `src/dockhand_mcp/client.py` -- the ONLY module that imports `httpx` (plus
  `runtime`). It owns base URL `{DOCKHAND_URL}/api`, the write gate, path
  segment validation/encoding, JSON/SSE body normalization, pagination
  envelopes and client-side slicing.
- `src/dockhand_mcp/schema.py` -- shared `Annotated` argument aliases so
  descriptions and constraints live in one place.
- `src/dockhand_mcp/results.py` -- `ListResult` and `DeletedResult` TypedDicts
  plus `list_result`. Returning these gives the SDK a real `outputSchema`.
- `src/dockhand_mcp/helpers/` -- one module per domain (`system`, `containers`,
  `stacks`, `resources`) plus `_shared.py` (`paged`, `one`, `write`, `deleted`).
- Read tools register when `dockhand_mcp.helpers` is imported. Write tools
  register through `helpers.register_writes()`, called by
  `server.register_helpers` only after settings load and only when
  `DOCKHAND_READ_ONLY` is false. Never call write registration at module import
  time, and never copy `runtime.READ_ONLY_MODE` into a helper module.

## Dockhand API conventions

- Base path is `{DOCKHAND_URL}/api`; `client.request` joins the path and
  raises on non-2xx. Authentication is `Authorization: Bearer dh_...`; there is
  no session-cookie login.
- Environment-scoped endpoints require the `env` query param; the server
  requires `environment_id` on those tools because Dockhand returns empty
  arrays when it is omitted. `POST /api/containers/{id}/exec/run` uses `envId`,
  not `env`.
- Most Docker resource list endpoints return complete arrays with no
  server-side pagination; slice them client-side and return the standard
  envelope. `GET /api/activity` has native `limit`/`offset`/`total`.
- Long-running writes (stack create/start/stop/restart/deploy/down, image pull)
  are called with `Accept: application/json` (set as the client default) so
  Dockhand runs synchronously and returns final JSON. `client.json_body` also
  extracts the final `result` event if a proxy returns SSE instead. `get_job`
  polls jobs.
- Dockhand endpoint and parameter names must match the pinned OpenAPI v1.0.61
  (see `docs/research.md`); do not invent fields. When adding an endpoint,
  verify it in the official manual/OpenAPI and update `docs/research.md`.
- Path parameters are validated and percent-encoded with `client.path_segment`;
  reject `/`, `\\`, `?`, `#`, traversal and control characters.

## Tool conventions

- Every tool has annotations: `READ_ONLY` for reads, `WRITE_SAFE` for
  non-destructive writes, `WRITE_DESTRUCTIVE` for deletes/down/exec.
- Destructive tools take `confirm: Confirm = False` and call
  `runtime.require_confirm(confirm, "<tool>")` before touching the client.
- Tool docstrings are one line; parameter descriptions come from `schema.py`.
- Never log passwords, API tokens, compose/env content or exec commands.
  `runtime._safe_args` redacts by parameter name; add sensitive names to
  `runtime._SENSITIVE_KEY` if you introduce one. `runtime.safe_message` redacts
  `dh_` tokens and bearer values.
- Delete tools return `DeletedResult` (`deleted`, `status`); `remove_stack`
  returns Dockhand's JSON object so an API `warning` is preserved.
- `get_dashboard_stats` normalizes Dockhand's array-or-object response into
  `{"environments": [...], "query_id": "..."}` so its return type is stable.

## Error handling

- Decorate every `do_*` helper with `@runtime.dockhand_errors` so failures
  become coded `ToolError`s. Confirmation errors raised in a tool wrapper are
  already `DockhandMcpError` (a `ToolError`), so they pass through unchanged.
- Raise `runtime.DockhandMcpError(code, message)` for anticipated failures.
  Codes: `INVALID_INPUT`, `AUTH_FAILED`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`,
  `RATE_LIMITED`, `UPSTREAM_ERROR`, `BAD_RESPONSE`, `HTTP_ERROR`, `READ_ONLY`,
  `CONFIRMATION_REQUIRED`, `CONFIG_ERROR`, `INTERNAL_ERROR`.
- The decorator sets and resets the correlation ID, logs safe arguments, maps
  HTTP status codes (5xx -> `UPSTREAM_ERROR`), and redacts credentials from
  messages. Never raise a plain `RuntimeError` from a helper.

## Config / env conventions

- `.env.example` is the canonical list. `load_settings(env)` accepts a mapping
  so tests do not monkeypatch `os.environ`.
- Required: `DOCKHAND_URL` + `DOCKHAND_API_TOKEN`. Optional:
  `DOCKHAND_USER_AGENT`, `DOCKHAND_TIMEOUT`, `DOCKHAND_TLS_INSECURE`,
  `DOCKHAND_READ_ONLY`, `DOCKHAND_MAX_ROWS`.
- `DOCKHAND_API_TOKEN` must start with `dh_` and contain no whitespace; errors
  name the variable and never echo the value.
- `DOCKHAND_TLS_INSECURE` must be applied to the transport itself: httpx ignores
  `Client(verify=...)` when a custom transport is supplied. It defaults to false
  and logs a startup warning when true.
- Booleans accept `true/false/1/0/yes/no/on/off` (case-insensitive); invalid
  values abort startup. `tests/test_contracts.py` fails on an env var missing
  from `.env.example`.

## Testing rules

- No network calls in unit tests. `tests/fakes.py` provides `FakeClient`,
  `make_response`, `make_settings` and `call_tool`; `tests/conftest.py` clears
  the injected client, resets runtime flags and registers writes for the test
  process. Fresh-import read-only behavior is checked in a subprocess.
- Domain tests call `do_*` helpers directly with a fake client and assert
  request path/params/body plus result shaping; write tests also cover
  confirmation gates through `call_tool`.
- `tests/test_contracts.py` introspects `runtime.mcp.list_tools()` and asserts
  the registry matches `EXPECTED_TOOLS` and the README table, every tool has
  annotations and a one-line description, no tool exposes `kwargs`, list output
  schemas are the envelope, write tools are not registered at import,
  read-only mode skips write registration, only `client.py`/`runtime.py` import
  httpx, and helpers do not read the environment.
- `tests/test_runtime.py` covers error codes, redaction, correlation IDs and
  write/confirm gates.
- Live checks live in `tests/test_integration.py` and are skipped unless
  `DOCKHAND_INTEGRATION=1`. They are read-only by design and are not run in CI.

## Add a new tool (recipe)

1. Add a `do_<tool>(client: Client, ...)` helper in the right domain module; for
   lists use `_shared.paged`, for one object `_shared.one`, for mutations
   `_shared.write`/`deleted`.
2. Validate identifiers through the `schema.py` aliases, encode path segments
   with `client.path_segment`, and use `env` (or `envId` for exec/run).
3. Add a thin synchronous `@runtime.mcp.tool(annotations=...)` wrapper with a
   one-line docstring. Reads are module-level; writes go inside the module's
   `_register_*` function and its `_WRITE_REGISTRARS` tuple.
4. Destructive tools take `confirm: Confirm = False` and call
   `runtime.require_confirm`.
5. Add a helper test and update `tests/test_contracts.py`'s `EXPECTED_TOOLS`,
   `WRITE_TOOLS`/`DESTRUCTIVE`/`CONFIRM_TOOLS`, and the README tool table.
6. Run `uv run pytest tests/test_contracts.py -q`, then `check:commit`.

## Docs index

| Doc | Trust | Consult when |
| --- | --- | --- |
| `README.md` | Live | Configuring the server, tool list, result envelopes, troubleshooting |
| `.env.example` | Live | Adding or renaming an environment variable |
| `docs/research.md` | Live | Source URLs and verified Dockhand API/auth/safety facts |
| `pyproject.toml` | Live | Dependencies, scripts, Python version |
| `AGENTS.md` | Live | Commands, layout, conventions, verification tiers |

Code and this instruction file win over Live docs; Live docs win over
`README.md` prose where they disagree. If you change a convention, change this
file in the same commit.

## Releasing

Every push to `main` runs lint, typecheck, tests and docker build (`ci.yml`);
the release workflow (`release.yml`) runs mypy + tests and publishes
`ghcr.io/<owner>/<repo>:<version>` and `:latest` (SBOM + provenance
attestations), where `<version>` is read from `pyproject.toml`. Before
publishing, the release workflow fails closed if the `ghcr.io` `<version>` tag
already exists - version tags are immutable, so a push that does not bump
`version` fails the release at that gate. Releasing = bump `version` in
`pyproject.toml` and push to main. Git tags are not used for releases.
