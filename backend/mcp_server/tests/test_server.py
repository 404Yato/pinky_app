"""Exercise the actual ASGI lifespan and HTTP transport using the official client."""

import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mcp_server.tests.settings")

import httpx2
from django.db import OperationalError
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from mcp_server import server


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_ping_and_empty_catalogs(self):
        app = server.create_app()
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app)
            ) as client:
                async with streamable_http_client(
                    "http://localhost:8001/mcp", http_client=client
                ) as (read, write):
                    async with ClientSession(read, write) as session:
                        result = await session.initialize()
                        self.assertEqual(result.server_info.name, "Pinky MCP")
                        await session.send_ping()
                        self.assertEqual((await session.list_tools()).tools, [])
                        self.assertEqual((await session.list_resources()).resources, [])
                        self.assertEqual((await session.list_prompts()).prompts, [])
                        missing = await session.call_tool("get_book", {"id": 1})
                        self.assertTrue(missing.is_error)

    async def test_readiness_closes_database_connection(self):
        database = MagicMock()
        database.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
        with patch.object(server, "connection", database), patch.object(
            server, "close_old_connections"
        ) as close_old:
            self.assertTrue(await server.database_is_ready())
        close_old.assert_called_once()
        database.cursor.return_value.__enter__.return_value.execute.assert_called_once_with(
            "SELECT 1"
        )
        database.close.assert_called_once()

    async def test_readiness_closes_failed_database_connection(self):
        database = MagicMock()
        database.cursor.side_effect = OperationalError("private connection details")
        with patch.object(server, "connection", database), patch.object(
            server, "close_old_connections"
        ):
            self.assertFalse(await server.database_is_ready())
        database.close.assert_called_once()


class HealthTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, method, path, **kwargs):
        app = server.create_app()
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://localhost:8001"
            ) as client:
                return await client.request(method, path, **kwargs)

    async def test_liveness_never_checks_database(self):
        with patch.object(server, "database_is_ready", new_callable=AsyncMock) as check:
            response = await self.request("GET", "/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        check.assert_not_awaited()

    async def test_readiness_status(self):
        for ready, status_code, status in (
            (True, 200, "ready"),
            (False, 503, "unavailable"),
        ):
            with self.subTest(ready=ready):
                with patch.object(
                    server, "database_is_ready", new_callable=AsyncMock, return_value=ready
                ):
                    response = await self.request("GET", "/readyz")
                self.assertEqual(response.status_code, status_code)
                self.assertEqual(response.json(), {"status": status})

    async def test_untrusted_host_and_origin_are_rejected(self):
        for headers, status in (
            ({"host": "untrusted.example"}, 421),
            ({"origin": "https://untrusted.example"}, 403),
        ):
            with self.subTest(headers=headers):
                response = await self.request("POST", "/mcp", headers=headers, json={})
                self.assertEqual(response.status_code, status)
