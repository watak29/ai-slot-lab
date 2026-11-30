"""Read-only MCP interface for AI SLOT LAB.

The server exposes curated database queries only. It does not scrape providers,
write snapshots, alter settings, or execute arbitrary SQL.
"""
from __future__ import annotations

import hmac
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from storage import Database

mcp = FastMCP(
    "AI SLOT LAB",
    instructions=(
        "Use this server only to read AI SLOT LAB's stored slot-machine observations. "
        "All returned records are measured rows after the database's estimated/demo "
        "source filters. Missing values remain null. Do not describe the results as "
        "setting certainty or guaranteed future outcomes."
    ),
    json_response=True,
)


def _db() -> Database:
    return Database(os.environ.get("AI_SLOT_LAB_DB", "data/ai_slot_lab.sqlite3"), read_only=True)


def read_lab_catalog() -> dict[str, Any]:
    """Return stores and their available machines from measured data only."""
    db = _db()
    catalog = []
    for store in db.list_stores():
        catalog.append({"store": store, "machines": db.list_machines(store)})
    return {"stores": catalog}


def read_latest_machine(store: str, machine: str) -> dict[str, Any]:
    """Return the latest measured observation for each unit in one machine."""
    rows = _db().latest_per_unit(store, machine)
    return {"store": store, "machine": machine, "units": rows, "count": len(rows)}


def read_unit_history(
    store: str, machine: str, unit_no: int, limit: int = 30
) -> dict[str, Any]:
    """Return recent measured observations for one unit; limit is capped at 100."""
    safe_limit = max(1, min(int(limit), 100))
    rows = _db().query_snapshots(store, machine, int(unit_no), safe_limit)
    return {
        "store": store,
        "machine": machine,
        "unit_no": int(unit_no),
        "history": rows,
        "count": len(rows),
    }


def read_daily_machine_history(store: str, machine: str) -> dict[str, Any]:
    """Return the latest measured observation per unit and business date."""
    rows = _db().latest_daily_snapshots(store, machine)
    return {"store": store, "machine": machine, "daily_observations": rows, "count": len(rows)}


@mcp.tool()
def get_lab_catalog() -> dict[str, Any]:
    """Use this first to discover stores and machines that have measured data."""
    return read_lab_catalog()


@mcp.tool()
def get_latest_machine_data(store: str, machine: str) -> dict[str, Any]:
    """Read the latest measured data for every unit in a specified store and machine."""
    return read_latest_machine(store, machine)


@mcp.tool()
def get_unit_history(
    store: str, machine: str, unit_no: int, limit: int = 30
) -> dict[str, Any]:
    """Read recent measured history for one unit. Maximum 100 observations."""
    return read_unit_history(store, machine, unit_no, limit)


@mcp.tool()
def get_daily_machine_history(store: str, machine: str) -> dict[str, Any]:
    """Read daily measured observations for trend analysis."""
    return read_daily_machine_history(store, machine)


class BearerTokenMiddleware:
    """Small fail-closed bearer-token gate for the remote MCP HTTP endpoint."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            supplied = None
            for key, value in scope.get("headers", []):
                if key.lower() == b"authorization":
                    try:
                        scheme, credential = value.decode("latin-1").split(" ", 1)
                    except ValueError:
                        scheme, credential = "", ""
                    if scheme.lower() == "bearer":
                        supplied = credential
                    break
            if not supplied or not hmac.compare_digest(supplied, self.token):
                from starlette.responses import JSONResponse

                response = JSONResponse(
                    {"error": "unauthorized"}, status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app():
    """Create the protected Streamable HTTP ASGI app for deployment."""
    token = os.environ.get("AI_SLOT_LAB_MCP_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError(
            "Set AI_SLOT_LAB_MCP_TOKEN to a random secret of at least 32 characters."
        )
    app = mcp.streamable_http_app()
    app.add_middleware(BearerTokenMiddleware, token=token)
    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        create_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
    )
