import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from storage import Database
from mcp_server import create_app


class MCPAuthenticationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "auth.sqlite3")
        Database(self.db_path)
        self.token = "T7x9Q2m4V8p1K6n3R5w0B7c9D2f4H8j1"
        self.env = patch.dict(os.environ, {
            "AI_SLOT_LAB_DB": self.db_path,
            "AI_SLOT_LAB_MCP_TOKEN": self.token,
        })
        self.env.start()
        self.app = create_app()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://localhost:8000",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        self.env.stop()
        self.temp.cleanup()

    async def test_missing_token_is_401(self):
        response = await self.client.post("/mcp", json={})
        self.assertEqual(response.status_code, 401)

    async def test_wrong_token_is_401(self):
        response = await self.client.post(
            "/mcp", json={}, headers={"Authorization": "Bearer wrong-token"}
        )
        self.assertEqual(response.status_code, 401)

    async def test_non_bearer_scheme_is_401(self):
        response = await self.client.post(
            "/mcp", json={}, headers={"Authorization": "Basic abc"}
        )
        self.assertEqual(response.status_code, 401)

    async def test_bearer_without_credential_is_401(self):
        response = await self.client.post(
            "/mcp", json={}, headers={"Authorization": "Bearer"}
        )
        self.assertEqual(response.status_code, 401)

    async def test_valid_token_reaches_real_mcp_initialize_endpoint(self):
        initialize_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "ai-slot-lab-auth-test", "version": "1.0"},
            },
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

        # Explicitly run the real ASGI application's lifespan, then exercise
        # its actual Streamable HTTP /mcp endpoint rather than a dummy ASGI app.
        async with self.app.router.lifespan_context(self.app):
            response = await self.client.post(
                "/mcp", json=initialize_request, headers=headers
            )

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()["result"]
        self.assertEqual(result["protocolVersion"], "2025-03-26")
        self.assertEqual(result["serverInfo"]["name"], "AI SLOT LAB")
        self.assertTrue(response.headers.get("mcp-session-id"))

    def test_missing_or_short_token_prevents_startup(self):
        for token in ("", "a" * 31):
            with patch.dict(os.environ, {"AI_SLOT_LAB_MCP_TOKEN": token}):
                with self.assertRaises(RuntimeError):
                    create_app()


if __name__ == "__main__":
    unittest.main()
