import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from storage import Database
from mcp_server import BearerTokenMiddleware, create_app
from starlette.responses import PlainTextResponse


class MCPAuthenticationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "auth.sqlite3")
        Database(self.db_path)
        self.env = patch.dict(os.environ, {
            "AI_SLOT_LAB_DB": self.db_path,
            "AI_SLOT_LAB_MCP_TOKEN": "T7x9Q2m4V8p1K6n3R5w0B7c9D2f4H8j1",
        })
        self.env.start()
        self.app = create_app()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://testserver",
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

    async def test_valid_token_passes_authentication_gate(self):
        async def endpoint(scope, receive, send):
            response = PlainTextResponse("authenticated", status_code=200)
            await response(scope, receive, send)

        protected = BearerTokenMiddleware(
            endpoint, "T7x9Q2m4V8p1K6n3R5w0B7c9D2f4H8j1"
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=protected),
            base_url="http://testserver",
        ) as client:
            response = await client.post(
                "/mcp",
                headers={"Authorization": "Bearer T7x9Q2m4V8p1K6n3R5w0B7c9D2f4H8j1"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "authenticated")

    def test_missing_or_short_token_prevents_startup(self):
        for token in ("", "a" * 31):
            with patch.dict(os.environ, {"AI_SLOT_LAB_MCP_TOKEN": token}):
                with self.assertRaises(RuntimeError):
                    create_app()


if __name__ == "__main__":
    unittest.main()
