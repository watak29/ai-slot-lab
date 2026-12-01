#!/usr/bin/env bash
set -Eeuo pipefail

export PORT=8000
export AI_SLOT_LAB_DB="${AI_SLOT_LAB_DB:-/data/ai_slot_lab.sqlite3}"

mkdir -p /data

# The MCP server is read-only and deliberately refuses to create a missing DB.
# Initialize an empty schema on the persistent volume on first boot.
if [[ ! -f "$AI_SLOT_LAB_DB" ]]; then
  echo "[start] No database found; initializing an empty SQLite database at $AI_SLOT_LAB_DB"
  python -c 'import os; from storage import Database; Database(os.environ["AI_SLOT_LAB_DB"])'
fi

echo "[start] Starting MCP on 0.0.0.0:8000"
python mcp_server.py &
MCP_PID=$!

# Streamlit listens inside the Machine only. fly.toml exposes MCP port 8000,
# not Streamlit port 8501, until a separate authentication design is approved.
echo "[start] Starting private Streamlit on 0.0.0.0:8501 (not publicly routed)"
streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true &
STREAMLIT_PID=$!

cleanup() {
  echo "[start] Stopping child processes"
  kill "$MCP_PID" "$STREAMLIT_PID" 2>/dev/null || true
  wait "$MCP_PID" 2>/dev/null || true
  wait "$STREAMLIT_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if wait -n "$MCP_PID" "$STREAMLIT_PID"; then
  STATUS=0
else
  STATUS=$?
fi

echo "[start] A service process exited (status=$STATUS); stopping the other process too"
exit "$STATUS"
