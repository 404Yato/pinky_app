"""Local-only MCP foundation. No library tools are registered before OAuth."""

import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
django.setup()

from asgiref.sync import sync_to_async
from django.db import close_old_connections, connection
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.applications import Starlette


async def healthz(request: Request) -> JSONResponse:
    """Liveness does not depend on PostgreSQL."""
    return JSONResponse({"status": "ok"})


@sync_to_async(thread_sensitive=True)
def database_is_ready() -> bool:
    """Check connectivity without reading domain data or retaining a connection."""
    try:
        close_old_connections()
        # Bound failed connection attempts for the container readiness probe.
        # This affects only this process; existing explicit options take precedence.
        connection.settings_dict["OPTIONS"].setdefault("connect_timeout", 2)
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except Exception:
        # Health responses must not reveal credentials, hosts, or driver errors.
        return False
    finally:
        connection.close()


async def readyz(request: Request) -> JSONResponse:
    ready = await database_is_ready()
    return JSONResponse(
        {"status": "ready" if ready else "unavailable"},
        status_code=200 if ready else 503,
    )


def create_app() -> Starlette:
    """Each application owns a fresh SDK session manager and its lifespan."""
    mcp = MCPServer(
        "Pinky MCP",
        instructions="Local transport foundation. Library access is not enabled.",
    )
    mcp.custom_route("/healthz", methods=["GET"])(healthz)
    mcp.custom_route("/readyz", methods=["GET"])(readyz)
    # The SDK owns the session-manager lifespan; preserve it on the exported app.
    return mcp.streamable_http_app(
        host="127.0.0.1",
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
            allowed_origins=[
                "http://127.0.0.1:*",
                "http://localhost:*",
                "http://[::1]:*",
            ],
        ),
    )


app = create_app()
