# Dockhand API research notes

Research date: 2026-12-18. These notes record what was verified publicly about
Dockhand and its API before implementing `dockhand-mcp`. Every endpoint and
field used by this server appears in the official documentation and/or the
pinned Dockhand OpenAPI document; anything unverified was left out.

## What Dockhand is

Dockhand ("Docker management you will like") is a self-hosted Docker management
application: real-time container management, Compose stack orchestration and
Git-based stack deployment, image/volume/network management, multi-environment
support (local socket, direct TCP, or Hawser agent), logs/terminal, file
browser, backups, vulnerability scanning, schedules and an activity log. It is
built with SvelteKit/Bun and SQLite/PostgreSQL. The source is licensed under
BSL 1.1 (with an Apache 2.0 conversion after four years).

Sources:

- Official website: https://dockhand.pro
- Official manual: https://dockhand.pro/manual
- Official source repository: https://github.com/Finsys/dockhand
- Official releases (API doc, tokens and endpoint changes): https://github.com/Finsys/dockhand/releases
  (latest release observed at research time: v1.0.61, 2026-12-10)

## API surface and specification

- Dockhand exposes a REST API under `/api/` (base URL convention:
  `https://your-dockhand-host/api/...`).
- The manual's **API reference** section lists endpoints for containers,
  stacks, git stacks, images, volumes, networks, registries, backups, labels,
  tags, schedules, activity, health and more.
- Since 1.0.43 Dockhand can serve its own generated OpenAPI 3 document at
  `GET /api/docs` (JSON) and a bundled Scalar viewer at `GET /api/docs/ui`.
  These routes are **off by default** (404 unless the environment variable
  `FEAT_API_DOCS=true` is set on the Dockhand container), and when enabled they
  are unauthenticated; every other API route still requires auth.
- The OpenAPI document is described as generated from `src/routes/**/+server.ts`
  (OpenAPI 3.0.3, info version 1.0.61, 292 paths at research time).
- For offline verification this implementation used the Dockhand v1.0.61
  OpenAPI document pinned by the community `strausmann/mcp-dockhand` project
  from upstream tag `v1.0.61` (commit `c1c7367`):
  https://github.com/strausmann/mcp-dockhand/blob/main/docs/dockhand-openapi.json
  (file commit `94d2d874597fa60e9ea16a30971013e09b1a63b6`, 2026-12-12) and
  cross-checked the endpoint list, parameters, auth model, long-running
  operation behavior and safety notes against the official manual.

## Authentication

Official manual, "API reference > Authentication" (API tokens since 1.0.25):

- **Bearer token** (used by this server): `Authorization: Bearer dh_...` for
  CI/CD, scripts and automation. Tokens are created at **Profile > API tokens**
  (click the avatar in the sidebar), shown once, and all start with `dh_`.
- Tokens are hashed with Argon2id before storage; each user can have up to 25
  active tokens; a bearer token cannot create new tokens (prevents leaked-token
  bootstrapping); token creation requires a cookie session with password
  confirmation.
- Failed auth attempts are rate-limited (manual: 15 failures/min -> 5-minute
  cooldown; OpenAPI `bearerAuth` description: 10 failures/IP -> 429 for 5
  minutes). A rejected token is not retried by this server.
- **Session cookie** (`dockhand_session`) is the browser/UI method; this server
  deliberately does not implement username/password login or cookie handling.
- The token is only evaluated on `/api/*` and `/metrics` when no session cookie
  is present, and acts as the user who created it with that user's roles. The
  manual notes that in the Community edition an API token carries full access.

## API conventions verified

- **Base path**: `/api`; `GET /api/health` is the liveness probe (public in
  the spec, security `[]`; returns `{status, timestamp}`).
- **Environment scoping**: most Docker resource endpoints accept an `env` query
  parameter (environment id from `GET /api/environments`). The OpenAPI
  description for `GET /api/containers` states an empty array is returned if
  `env` is omitted; `GET /api/stacks`, `GET /api/images`, `GET /api/volumes`
  and `GET /api/networks` follow the same pattern. `POST /api/containers/{id}/exec/run`
  uses `envId` (not `env`) query parameter. `POST /api/containers` also accepts
  `env`.
- **Request bodies**: JSON endpoints require `Content-Type: application/json`;
  sending a POST/PUT with a body without it is a parse error.
- **Pagination/filtering**: most list endpoints return complete arrays with no
  pagination. `GET /api/activity` accepts `environmentId`, `containerId`,
  `containerName`, `actions`, `labels`, `fromDate`, `toDate`, `limit`,
  `offset` and returns `{events, total, limit, offset}`.
- **Long-running operations**: `POST /api/stacks`, `/api/stacks/{name}/start`,
  `/stop`, `/restart`, `/deploy`, `/down`, `/api/images/pull`, `/api/images/push`,
  `/api/images/scan`, `/api/batch` and git stack create/deploy return a job id
  (`{jobId}`) by default or stream Server-Sent Events for some endpoints. The
  official manual documents that sending `Accept: application/json` makes them
  run synchronously and return a single JSON result (`{success, output|error}`)
  with no polling. This server sets `Accept: application/json` on every request.
  `GET /api/jobs/{id}` polls a job's status/lines/result.
- **Key response shapes** (from OpenAPI and manual):
  - `GET /api/environments` -> array of `{id, name, connectionType, host,
    port, protocol, icon, publicIp, timezone, hasTlsKey, hasHawserToken}`;
    private TLS keys and Hawser tokens are never returned.
  - `GET /api/containers?env=&all=` -> array of
    `{id, name, image, state, status}`; `GET /api/containers/{id}?env=` returns
    the full Docker inspect payload.
  - `GET /api/containers/{id}/logs?env=&tail=&since=&until=` -> `{logs}`.
  - `GET /api/containers/{id}/stats?env=` -> `{cpuPercent, memoryUsage,
    memoryRaw, memoryCache, memoryLimit, memoryPercent, networkRx, networkTx,
    blockRead, blockWrite, timestamp}`.
  - `GET /api/containers/stats?env=` -> array of per-container snapshots,
    each carrying `stack`; shared snapshot refreshed at most every 4 seconds.
  - `GET /api/stacks/{name}/compose?env=` -> compose content and resolved
    compose/env paths; `GET /api/stacks/{name}/env/raw?env=` -> `{content,
    noEnvFile?}`; `GET /api/stacks/{name}/delete-preview?env=` ->
    `{stackName, sourceType, stackDir, gitDir, namedVolumes, canDeleteFiles}`.
  - `GET /api/images?env=` -> array with `Id`, `RepoTags`, `Size`, `Created`;
    `GET /api/volumes?env=` -> `Name`, `Driver`, `Mountpoint`, `Scope`,
    `CreatedAt`; `GET /api/networks?env=` -> `Id`, `Name`, `Driver`, `Scope`,
    `Internal`, `Attachable`.
  - `GET /api/system?env=` -> aggregated Docker/host/runtime/database/stats;
    `GET /api/dashboard/stats?env=` -> array per environment, or a single
    object when `env` matches.
  - `GET /api/activity` -> `{events, total, limit, offset}`.
  - `POST /api/containers/{id}/exec/run?envId=` body `{cmd, user?,
    workingDir?}` -> `{stdout, stderr, exitCode}` (finite command, ~30s ceiling
    on remote Hawser/TCP environments).

## Safety semantics verified

- `DELETE /api/containers/{id}` removes a container (and Dockhand's auto-update
  schedule/pending-update record); `stop`/`pause`/`remove`/`update` on
  Dockhand's own container return **409**. `force` exists for removal of a
  running container.
- `POST /api/containers/{id}/start|stop|restart|pause|unpause|rename` change
  container state; `POST /api/containers/{id}/exec/run` executes an arbitrary
  argv in a container.
- `POST /api/stacks/{name}/down` body `{removeVolumes}` removes containers and
  networks (`docker compose down`, files kept); `DELETE /api/stacks/{name}`
  removes compose down + files (query `files` defaults **true**) and database
  records, with optional `force` and `volumes` (also removes named volumes);
  it can return a `warning` when a forced removal swallows a failed compose
  down.
- `POST /api/stacks/{name}/deploy` body `{pull, respectPullPolicy, build,
  pullBase, forceRecreate}` redeploys a stack.
- `DELETE /api/images/{id}` (optional `force`) and `DELETE /api/volumes/{name}`
  (optional `force`) and `DELETE /api/networks/{id}` remove Docker resources;
  removing an image in use returns 409. Volume deletion is data loss.
- `GET /api/containers/{id}/logs` and stats are reads; `GET
  /api/stacks/{name}/delete-preview` is a read for previewing stack deletion.
- The official manual warns that creating a container or editing a stack can do
  anything the Docker daemon can do on that host (bind mounts, privileged
  containers, Docker socket mounts), so containment must come from Dockhand
  permissions/network isolation and a dedicated token.

## TLS / self-hosted considerations

- Dockhand runs self-hosted, commonly on localhost/LAN or behind a reverse
  proxy; `http://host:3000` is common on trusted LANs.
- For HTTPS, Dockhand uses a PEM certificate you supply (it does not generate
  self-signed certificates and does not serve HTTP and HTTPS in parallel).
- This server verifies TLS by default. `DOCKHAND_TLS_INSECURE=true` is an
  explicit opt-in for a trusted self-signed certificate (applied to the httpx
  transport) and logs a warning at startup; there is no silent disable and no
  implicit fallback.

## Existing MCP servers compared

- Official manual's API reference mentions the community
  [`strausmann/mcp-dockhand`](https://github.com/strausmann/mcp-dockhand)
  (MIT, TypeScript/Node, Streamable HTTP transport) with 280+ tools generated
  from a pinned Dockhand OpenAPI document, session login with auto-relogin or a
  `DOCKHAND_API_TOKEN` bearer token, SSE parsing, environment filters,
  `MCP_READ_ONLY` and allow/deny tool filters. `markhaines/dockhand-mcp` is
  marked deprecated in favor of it.
- This Python `dockhand-mcp` follows the sibling Python MCP server conventions
  in this ecosystem instead: stdio transport, `mcp` SDK v2, `httpx`,
  Pydantic-typed arguments, read-first core with writes unregistered unless
  `DOCKHAND_READ_ONLY=false`, destructive tools gated by `confirm=true`, typed
  result envelopes, structured coded errors with redaction, and mocked unit
  tests plus an opt-in live read-only test tier.
