# dockhand-mcp

An MCP server (stdio) for the [Dockhand](https://dockhand.pro) Docker
management REST API. Connect your AI assistant to a self-hosted Dockhand
instance to inspect environments, containers, logs and stats, Compose stacks,
images, volumes, networks and activity, and (when explicitly enabled) manage
container and stack lifecycle.

Single Python package, one HTTP client created at startup, configuration via
environment variables only. Built on the official
[`mcp`](https://pypi.org/project/mcp/) SDK (high-level server API) and `httpx`.
Research notes and verified API sources are in [`docs/research.md`](docs/research.md).

> **Safety model:** reads are always available. Write tools are only
> registered when `DOCKHAND_READ_ONLY=false`. Destructive tools additionally
> require `confirm=true`, and every tool carries MCP annotations so clients can
> warn before mutating anything. These are defense-in-depth measures, not a
> substitute for access control in Dockhand: use a dedicated API token, keep
> Dockhand off untrusted networks, and understand that container/stack/stacks
> write access can amount to host-level Docker control (bind mounts, privileged
> containers, exec). In Dockhand's Community edition an API token acts as its
> user with full access; Enterprise RBAC is enforced server-side.

## Requirements

- Dockhand with API token support (1.0.25+). API tokens are created in
  **Profile > API tokens** and start with `dh_`; the value is shown only once.
- The server uses only the official bearer-token flow
  (`Authorization: Bearer dh_...`). It does not log in with a username and
  password or store session cookies.
- Access to the OpenAPI document is not required by this server. Dockhand
  serves `/api/docs` only when `FEAT_API_DOCS=true`; this server was built
  against the Dockhand 1.0.61 OpenAPI document (see `docs/research.md`).

## Configuration

| Variable                  | Required | Default                 | Description                                                        |
| ------------------------- | -------- | ----------------------- | ------------------------------------------------------------------ |
| `DOCKHAND_URL`            | yes      | -                       | Dockhand base URL (no `/api` suffix), e.g. `https://dockhand.example.com` or `http://192.168.1.10:3000` |
| `DOCKHAND_API_TOKEN`      | yes      | -                       | Dockhand API token (`dh_...`), sent as `Authorization: Bearer`      |
| `DOCKHAND_USER_AGENT`     | no       | `dockhand-mcp/<version>` | HTTP `User-Agent` header                                           |
| `DOCKHAND_TIMEOUT`        | no       | `30`                    | HTTP request timeout, seconds (raise for long stack deploys/pulls) |
| `DOCKHAND_TLS_INSECURE`   | no       | `false`                 | Opt-in only: `true` disables TLS certificate verification (self-signed) |
| `DOCKHAND_READ_ONLY`      | no       | `true`                  | `true` does not register any write tool (default); set `false` to enable writes |
| `DOCKHAND_MAX_ROWS`       | no       | `100`                   | Hard cap on rows returned by a paginated list tool                 |

Missing `DOCKHAND_URL`/`DOCKHAND_API_TOKEN` or an invalid value aborts startup
with a clear error. The token must start with `dh_` and contain no whitespace;
error messages name the variable, never the token value. Booleans accept
`true/false/1/0/yes/no/on/off` (case-insensitive). `DOCKHAND_URL` may include a
subpath but must be an absolute `http(s)` URL without embedded credentials, a
query string or a fragment. `.env.example` is the canonical list.

### Self-hosted / LAN URLs and TLS

`DOCKHAND_URL` is the base URL you use in a browser, for example
`http://localhost:3000`, `http://192.168.1.10:3000` on a trusted LAN, or
`https://dockhand.example.com` behind a reverse proxy. Every request goes to
`{DOCKHAND_URL}/api/...`; do not append `/api` yourself.

Dockhand can serve HTTPS from a PEM certificate you supply and does not
generate self-signed certificates. If your Dockhand uses a certificate from a
trusted CA or an internal CA, keep `DOCKHAND_TLS_INSECURE=false` (the default).
For a **trusted** self-signed host, set `DOCKHAND_TLS_INSECURE=true`:
verification is disabled explicitly and only via that variable, applied to the
HTTP transport itself, and the server logs a startup warning. There is no
silent fallback to unverified TLS.

## Result shapes

All requests are scoped to `{DOCKHAND_URL}/api`. Every environment-scoped tool
takes `environment_id` and forwards it as the `env` query parameter (the
exec-endpoint uses `envId`, matching Dockhand). Dockhand returns empty arrays
for most resource lists when `env` is omitted, so `environment_id` is required
on those tools; call `list_environments` first.

Paginated list tools accept `offset`/`limit` and return a uniform envelope:

```json
{
  "items": [{"id": "a1b2c3d4e5f6", "name": "immich_server", "state": "running"}],
  "total_count": 42,
  "returned_count": 1,
  "has_more": true,
  "next_offset": 1,
  "query_id": "abc123def456"
}
```

`limit` defaults to 50 and is clamped to `DOCKHAND_MAX_ROWS`. Dockhand's
container, stack, image, volume and network list endpoints return full arrays
without server-side pagination, so the slice and `has_more` flag are computed
client-side; `list_activity` uses Dockhand's native `offset`/`limit`/`total`
pagination and is still capped by `DOCKHAND_MAX_ROWS`. `query_id` is the same
correlation ID written to stderr, so a tool call can be lined up with server
logs.

`get_*` tools return the Dockhand object directly (`get_dashboard_stats`
normalizes its response to `{"environments": [...], "query_id": "..."}`).
Container start/stop/restart/pause/unpause/rename, stack lifecycle/pull and
`exec_container` return the API's JSON object. Deletes return
`{"deleted": true, "status": 200}`; `remove_stack` returns Dockhand's
`{"success": true, "warning": "..."}` object so a warning is not lost.

Long-running write endpoints (stack create/start/stop/restart/deploy/down and
image pull) are called with `Accept: application/json`, which Dockhand
documents as synchronous mode returning the final JSON result instead of a job
id or SSE stream. If a proxy still returns an SSE stream, the client extracts
the final `result` event. `get_job` remains available for jobs started outside
this server.

Failures are MCP tool errors with a code prefix: `INVALID_INPUT`, `NOT_FOUND`,
`AUTH_FAILED`, `FORBIDDEN`, `CONFLICT`, `RATE_LIMITED`, `UPSTREAM_ERROR`,
`BAD_RESPONSE`, `READ_ONLY`, `CONFIRMATION_REQUIRED`, `CONFIG_ERROR`,
`HTTP_ERROR` or `INTERNAL_ERROR`. Credentials (`dh_...`, `Bearer` values,
URL userinfo), compose/env content and exec commands are redacted before any
message reaches the model or logs.

## Tools

Read tools are always registered. Write tools are only registered when
`DOCKHAND_READ_ONLY=false`; destructive tools are annotated destructive and
require `confirm=true`.

### System, environments and activity

| Tool | Description |
| --- | --- |
| `health()` | Check Dockhand's liveness endpoint (`GET /api/health`; read) |
| `list_environments(offset, limit)` | List Docker environments (hosts) known to Dockhand (read) |
| `get_environment(environment_id)` | Get one Docker environment by id (read) |
| `get_system_info(environment_id)` | Get Docker daemon, host, runtime, database and count info (read) |
| `get_dashboard_stats(environment_id)` | Get aggregated dashboard stats for all or one environment (read) |
| `list_activity(environment_id, container_id, container_name, actions, labels, from_date, to_date, offset, limit)` | List container activity events with filters and pagination (read) |
| `get_job(job_id)` | Poll a background job's status and accumulated output lines (read) |

### Containers

| Tool | Description |
| --- | --- |
| `list_containers(environment_id, include_stopped, offset, limit)` | List containers in an environment (read) |
| `get_container(environment_id, container_id)` | Get the full Docker inspect payload for a container (read) |
| `get_container_logs(environment_id, container_id, tail, since, until)` | Get trailing stdout/stderr logs as a single string (read) |
| `get_container_stats(environment_id, container_id)` | Get a one-shot CPU/memory/network/block-IO snapshot (read) |
| `list_containers_stats(environment_id, offset, limit)` | Get stats for every running container in an environment (read) |
| `start_container(environment_id, container_id)` | Start a stopped container (write) |
| `stop_container(environment_id, container_id)` | Stop a running container (write; Dockhand refuses its own container with 409) |
| `restart_container(environment_id, container_id)` | Restart a container (write) |
| `pause_container(environment_id, container_id)` | Pause all processes in a running container (write) |
| `unpause_container(environment_id, container_id)` | Resume a paused container (write) |
| `rename_container(environment_id, container_id, name)` | Rename a container (write) |
| `remove_container(environment_id, container_id, force, confirm)` | Remove a container and its schedules/records (destructive; requires `confirm=true`) |
| `exec_container(environment_id, container_id, cmd, user, working_dir, confirm)` | Run a short non-interactive command in a container (destructive; requires `confirm=true`) |

### Compose stacks

| Tool | Description |
| --- | --- |
| `list_stacks(environment_id, offset, limit)` | List compose stacks for an environment (read) |
| `get_stack_compose(environment_id, name)` | Get a stack's compose file content and resolved paths (read) |
| `get_stack_env_raw(environment_id, name)` | Get a stack's raw `.env` file content as written (read) |
| `preview_stack_delete(environment_id, name)` | Preview directories and named volumes a stack delete would remove (read) |
| `create_stack(environment_id, name, compose, raw_env_content, start, pull, build, force_recreate)` | Create a compose stack from content, optionally deploying it (write) |
| `start_stack(environment_id, name)` | Start a stack (docker compose up) synchronously (write) |
| `stop_stack(environment_id, name)` | Stop a stack (docker compose stop) synchronously (write) |
| `restart_stack(environment_id, name, mode)` | Restart a stack in restart, ordered or recreate mode (write) |
| `deploy_stack(environment_id, name, pull, respect_pull_policy, build, pull_base, force_recreate)` | Redeploy a stack with optional pull/build options (write) |
| `down_stack(environment_id, name, remove_volumes, confirm)` | Take a stack down, removing containers and networks (destructive; requires `confirm=true`) |
| `remove_stack(environment_id, name, force, volumes, files, confirm)` | Remove a stack, its containers and optionally its volumes/files (destructive; requires `confirm=true`) |

### Images, volumes and networks

| Tool | Description |
| --- | --- |
| `list_images(environment_id, offset, limit)` | List Docker images for an environment (read) |
| `list_volumes(environment_id, offset, limit)` | List Docker volumes for an environment (read) |
| `list_networks(environment_id, offset, limit)` | List Docker networks for an environment (read) |
| `pull_image(environment_id, image, scan_after_pull)` | Pull an image and wait for the synchronous result (write) |
| `remove_image(environment_id, image_id, force, confirm)` | Remove an image by ID or name (destructive; requires `confirm=true`) |
| `remove_volume(environment_id, name, force, confirm)` | Remove a volume by name; data loss (destructive; requires `confirm=true`) |
| `remove_network(environment_id, network_id, confirm)` | Remove a network by ID (destructive; requires `confirm=true`) |

Typical flow: call `list_environments` to discover valid environment IDs, then
`list_containers` / `list_stacks` and their `get_*` tools. Use
`preview_stack_delete` before `remove_stack`, and avoid `volumes=true` /
`remove_volumes=true` unless you intend irreversible data loss. `exec_container`
is non-interactive and intended for short commands (~30s ceiling on remote
environments per Dockhand's manual).

## Example configuration

```json
{
  "mcpServers": {
    "dockhand": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/YOURNAME/dockhand-mcp", "dockhand-mcp"],
      "env": {
        "DOCKHAND_URL": "https://dockhand.example.com",
        "DOCKHAND_API_TOKEN": "dh_your-api-token"
      }
    }
  }
}
```

With Docker, pass secrets through from your environment so they never appear
in the config file:

```json
{
  "mcpServers": {
    "dockhand": {
      "command": "docker",
      "args": ["run", "-i", "--rm",
        "-e", "DOCKHAND_URL",
        "-e", "DOCKHAND_API_TOKEN",
        "ghcr.io/YOURNAME/dockhand-mcp:latest"]
    }
  }
}
```

`-e VAR` without a value passes the variable through from your shell.

### Self-signed certificates

Set `DOCKHAND_TLS_INSECURE=true` only for a trusted instance with a self-signed
certificate. The flag is applied to the HTTP transport itself, which is what
httpx actually consults when a custom transport is supplied. The server logs a
warning at startup; prefer installing a certificate from a trusted CA or using
an internal CA.

## Troubleshooting

- **Connection refused / timeout**: verify `DOCKHAND_URL` is reachable from
  the MCP process (in Docker on Linux, `localhost` is the container, not the
  host; use `host.docker.internal` or the LAN address). Raise
  `DOCKHAND_TIMEOUT` for slow stack deploys or image pulls.
- **401 `AUTH_FAILED`**: the token is missing, wrong, expired or revoked.
  Dockhand rate-limits failed bearer attempts and puts the IP into a 5-minute
  cooldown (429 `RATE_LIMITED`); create a fresh token in Profile > API tokens.
  Tokens cannot create or revoke tokens by design.
- **403 `FORBIDDEN`**: the token's user lacks permission (Enterprise RBAC,
  environment scope, or an admin-only action such as changing Dockhand's own
  container).
- **409 `CONFLICT`**: Dockhand refuses stop/pause/remove/update of its own
  container, or an image is in use / has dependent children.
- **Empty lists**: environment-scoped tools require a valid `environment_id`;
  call `list_environments`. An unreachable Docker host can also produce an
  empty list (Dockhand sets `X-Dockhand-Env-Error: unreachable` on the raw API;
  check the environment with `get_environment` / `get_system_info`).
- **Write tools missing**: `DOCKHAND_READ_ONLY` defaults to `true`; set it to
  `false` to register write tools.
- **`/api/docs` returns 404**: expected unless Dockhand is started with
  `FEAT_API_DOCS=true`; this server does not need it at runtime.
- **TLS errors**: use a trusted certificate, or explicitly opt in with
  `DOCKHAND_TLS_INSECURE=true` for a trusted self-signed host.
- **Stack deploy returns a job id instead of a result**: this server sends
  `Accept: application/json`, which Dockhand documents as synchronous. If a
  reverse proxy rewrites headers, call `get_job(job_id)` to poll.

## Development

```bash
uv sync --group dev   # install deps into .venv
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q      # unit tests (HTTP mocked, no network)
docker build -t dockhand-mcp:dev .
```

Entrypoint: `python -m dockhand_mcp` (stdio transport only). Logs go to stderr;
stdout is MCP stdio only.

Live read-only checks are opt-in (never run by default):

```powershell
$env:DOCKHAND_URL = "https://dockhand.example.com"
$env:DOCKHAND_API_TOKEN = "dh_..."
$env:DOCKHAND_INTEGRATION = "1"
uv run pytest -q -m integration
```

## Releasing

Every push to `main` runs lint, typecheck, tests and a Docker build (`ci.yml`);
the release workflow (`release.yml`) runs mypy + tests and publishes
`ghcr.io/<owner>/<repo>:<version>` and `:latest` (with SBOM and provenance
attestations), where `<version>` is read from `version` in `pyproject.toml`.
Version tags are immutable: the release workflow refuses to overwrite an
existing `<version>` tag (fail-closed), so to release, bump the version and
merge to main. Git tags are not used.

## License

[MIT](LICENSE)
