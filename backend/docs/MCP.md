# Local MCP foundation

Pinky runs REST and MCP as separate Python processes in the same repository.
REST continues to use Gunicorn and SimpleJWT. MCP uses the official Python SDK's
v2 `mcp.server.mcpserver.MCPServer` and Uvicorn with Streamable HTTP, stateless requests,
and JSON responses. Both processes can use the same PostgreSQL database.

This delivery initializes the transport only. Tools, resources, and prompts are
empty. There is no OAuth, test identity, library access, public endpoint, or
ChatGPT connection. Keep the service on loopback. Authentication and object-level
authorization must be implemented before registering any library capabilities.

## Install on Windows

Run these commands from `backend/`:

```powershell
py -0p
# Only create the environment if .venv does not exist:
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe -m pip check
```

If `.venv` already exists, inspect its interpreter before reusing it; do not
recreate it blindly. Select `.venv\Scripts\python.exe` in the IDE. Directly
invoking this executable avoids PowerShell activation-policy problems and an
unrelated global `python`. Do not change the machine execution policy for setup.

On Linux/macOS, use `python3.14 -m venv .venv`, then substitute
`.venv/bin/python` for the Windows executable in the commands below.

`requirements-mcp.txt` includes the unchanged REST requirements plus exact pins
for MCP, Uvicorn, and additional transitive dependencies. `pywin32` is conditional
on Windows. Do not install the independent `fastmcp` distribution. MCP is pinned
to **2.4.1**, following the project owner's preference for SDK v2. Uvicorn is
pinned to **0.58.0** without optional extras. See the
[official v2 SDK documentation](https://py.sdk.modelcontextprotocol.io/) and
[migration guide](https://py.sdk.modelcontextprotocol.io/migration/).

The server uses `MCPServer`; transport options are passed to
`streamable_http_app()`. The HTTP test client uses `httpx2`, transport streams
unpack into `(read, write)`, and Python result fields use snake_case. These are
SDK v2 interfaces; the MCP wire protocol remains handled by the SDK.

Existing v1 environments can run the same installation command to upgrade.
Pip may retain unused v1 transitive packages; a newly created environment installs
only the current pinned requirements. The v2 implementation does not import the
old `httpx`, `httpx-sse`, or `pydantic-settings` packages.

Local validation used Python **3.14.11**. The Docker image remains
`python:3.14.2-slim-bookworm`; that exact interpreter and Linux dependency set
still need a Docker build and test. Neither the global interpreter nor the
Docker base image was upgraded.

## Configure and run locally

If `backend/.env` does not exist, copy `.env.example` to `.env`, then replace
the placeholders with local development values. Do not overwrite an existing
file or commit secrets. Django requires the following variables even when
only testing the MCP transport:

| Variable | Local configuration |
| --- | --- |
| `SECRET_KEY` | Your development Django secret |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Local PostgreSQL credentials |
| `DB_HOST` | `127.0.0.1` or `localhost` |
| `DB_PORT` | Usually `5432` |
| `DJANGO_SETTINGS_MODULE` | Defaults to `config.settings.development`; an existing environment value takes precedence |

The existing `DEBUG` and `ALLOWED_HOSTS` variables retain their Django meaning.
MCP has its own local Host/Origin allowlist; Django middleware does not wrap the
separate ASGI application. Superuser variables are not needed for MCP.

```powershell
.\.venv\Scripts\python.exe -m uvicorn mcp_server.server:app --host 127.0.0.1 --port 8001
```

Stop with Ctrl+C. Startup calls `django.setup()` but does not apply migrations,
collect static files, create users, or query library tables. Missing Django
configuration prevents startup. PostgreSQL unavailability does not prevent the
transport from starting, but readiness returns 503.

| Endpoint | Behavior |
| --- | --- |
| `http://127.0.0.1:8001/mcp` | MCP protocol; initialize before invoking protocol operations |
| `http://127.0.0.1:8001/healthz` | 200, `{"status":"ok"}` while the process is alive; no database check |
| `http://127.0.0.1:8001/readyz` | 200, `{"status":"ready"}` after `SELECT 1`, otherwise 503, `{"status":"unavailable"}` |

Readiness executes its synchronous Django database check in a thread-sensitive
worker, closes its connection afterward, and omits driver/credential details
from the response. Its PostgreSQL connection timeout defaults to two seconds;
an explicitly configured Django connection timeout takes precedence. This is
connectivity readiness, not a migration/schema readiness check.

```powershell
Invoke-RestMethod http://127.0.0.1:8001/healthz
Invoke-RestMethod http://127.0.0.1:8001/readyz
```

## Docker development profile

Run from the repository root, with Docker Engine and Compose available. The
existing Compose configuration reads **root `.env`**, whereas direct Django
execution reads **`backend/.env`**. Configure the root file independently with
local PostgreSQL credentials and a Django secret. Do not copy production secrets.

```powershell
docker compose --profile mcp config --quiet
docker compose --profile mcp up --build -d
docker compose --profile mcp ps
docker compose --profile mcp logs mcp
docker compose --profile mcp restart mcp
# Stop only MCP while leaving REST and PostgreSQL running:
docker compose --profile mcp stop mcp
```

To run only MCP and its PostgreSQL dependency:

```powershell
docker compose --profile mcp up --build -d mcp
```

The optional `mcp` profile builds `pinky-mcp` with
`REQUIREMENTS_FILE=requirements-mcp.txt`; REST still defaults to
`requirements.txt`. MCP connects to `db:5432`, listens inside the container on
port 8001, and publishes **only `127.0.0.1:8001`**. Its direct Uvicorn command
bypasses the REST startup script. Only the existing REST startup performs
migrations, static collection, and optional administrator creation. Starting
MCP alone does not initialize a new application's database schema.

The MCP healthcheck uses `/readyz`. PostgreSQL remains unpublished. Production
Compose, proxy configuration, TLS, and public DNS are unchanged.

## Automated checks

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s mcp_server/tests -t . -v
```

The six tests cover SDK initialization and ping over the actual ASGI HTTP
transport; empty tool/resource/prompt catalogs; an unknown tool error; liveness
independent of PostgreSQL; readiness success/failure and connection cleanup;
and rejection of an external Host or Origin. Each ASGI application gets its own
SDK session manager and lifespan. The isolated test settings configure no
database and must never be used to run the development server.

Before declaring REST regression coverage complete, configure a **development**
PostgreSQL account that can create a disposable Django test database, then run:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test inventory authentication --noinput
```

Use a dedicated test/development environment, never production credentials.
For Docker dependency validation on the pinned Python 3.14.2 image:

```powershell
docker compose --profile mcp build mcp
docker compose --profile mcp run --rm --no-deps mcp python -m pip check
docker compose --profile mcp run --rm --no-deps mcp python -m unittest discover -s mcp_server/tests -t . -v
```

## Optional MCP Inspector

Start the local server, then launch a reviewed version of the
[official MCP Inspector](https://github.com/modelcontextprotocol/inspector)
using its documented installation command. Node/npm, if used by Inspector, are
development tooling only and are not added to the MCP runtime or repository.
Select Streamable HTTP and connect to `http://127.0.0.1:8001/mcp`. Verify
initialization, ping, and an empty tool list. No OAuth credentials are needed in
this empty local foundation. Do not disable Inspector's own proxy authentication.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| `No module named mcp` or `uvicorn` | Use the `.venv` executable and install `requirements-mcp.txt`. |
| `Set the SECRET_KEY environment variable` | Configure `backend/.env` for direct execution, or root `.env` for Compose. |
| Missing `DB_*` configuration | Supply all five database variables even for transport-only smoke checks. |
| `/readyz` returns 503 | Check PostgreSQL, credentials, and host; use `db` inside Compose and loopback outside it. |
| `/healthz` works but a browser GET to `/mcp` does not | Use an MCP client with the protocol's HTTP headers and initialization flow. |
| HTTP 421 or 403 at `/mcp` | Use the documented loopback URL and a local HTTP Origin. Do not disable the checks. |
| Port 8001 is occupied | Stop the conflicting local process or use another local port in Uvicorn and the client URL. |
| `docker` is unavailable | Install/start Docker separately; do not report container validation as passed. |

## Validation record and next milestones

Validated on 2026-12-28, Windows, Python 3.14.11, official MCP SDK 2.4.1:

- Requirements installed in the existing `.venv` and a separate clean environment.
- `pip check` and all six protocol/health tests passed.
- A real local Uvicorn subprocess passed health 200, PostgreSQL-unavailable
  readiness 503, initialization, ping, empty tools, and unknown-tool checks using
  temporary development settings. No library database was accessed.
- Development Compose YAML parsed successfully; MCP profile and loopback binding
  were inspected. This is not equivalent to `docker compose config` or a build.

Pending: live PostgreSQL readiness success, REST database tests, Docker builds
and restart isolation, Python 3.14.2 runtime compatibility, and manual Inspector
validation. This session had no configured Django secret/database credentials
and no Docker executable. `manage.py check` with the unconfigured environment
failed on missing `SECRET_KEY`; it was not counted as passing.

Future deliveries will add scoped read tools and shared services, evaluate OAuth
compatibility, implement token verification and per-object authorization, then
test discovery and a development HTTPS connection with ChatGPT. Writes and
production deployment remain later milestones. The AGENTS roadmap phases are
not marked complete by this transport-only delivery.
