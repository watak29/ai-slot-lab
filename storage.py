from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


from source_policy import measured_source_sql

_MEASURED_SOURCE_SQL = measured_source_sql()


_FIELDS = (
    "games", "diff", "bb", "rb", "art", "max_medals",
    "total_starts", "combined_probability", "art_probability", "payout_rate",
)


class Database:
    """SQLite persistence layer used by the Streamlit UI.

    Missing measurements stay NULL. This module deliberately does not fetch
    data from websites; collection adapters must be separately authorized.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None, *, read_only: bool = False):
        raw_path = str(path or os.environ.get("AI_SLOT_LAB_DB", "data/ai_slot_lab.sqlite3"))
        self.read_only = read_only
        if read_only:
            if raw_path == ":memory:":
                raise ValueError("Read-only mode requires an existing database file.")
            if raw_path.startswith("file:"):
                self.path = raw_path + ("&" if "?" in raw_path else "?") + "mode=ro"
                self._uri = True
            else:
                resolved = Path(raw_path).expanduser().resolve()
                if not resolved.is_file():
                    raise FileNotFoundError(f"Read-only database does not exist: {resolved}")
                self.path = resolved.as_uri() + "?mode=ro"
                self._uri = True
        else:
            self.path = raw_path
            if raw_path != ":memory:" and not raw_path.startswith("file:"):
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
            self._uri = raw_path.startswith("file:")
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15, uri=self._uri)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            current_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if current_version > 1:
                raise RuntimeError(
                    f"Database schema {current_version} is newer than this app supports (1). "
                    "Upgrade the app before opening this database."
                )
            if self.path != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    store TEXT NOT NULL,
                    machine TEXT NOT NULL,
                    unit_no INTEGER NOT NULL,
                    business_date TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    games INTEGER,
                    diff INTEGER,
                    bb INTEGER,
                    rb INTEGER,
                    art INTEGER,
                    max_medals INTEGER,
                    total_starts INTEGER,
                    combined_probability REAL,
                    art_probability REAL,
                    payout_rate REAL,
                    raw_data TEXT,
                    event_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_machine_date
                    ON snapshots(store, machine, unit_no, business_date, id);
                CREATE INDEX IF NOT EXISTS idx_snapshots_store_date
                    ON snapshots(store, business_date, id);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_snapshots_event_hash
                    ON snapshots(event_hash);
                CREATE TABLE IF NOT EXISTS collection_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    message TEXT,
                    adapter TEXT,
                    fetched_count INTEGER NOT NULL DEFAULT 0,
                    inserted_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS collector_leases (
                    lease_name TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
            """)
            if current_version == 0:
                conn.execute("PRAGMA user_version = 1")

    @staticmethod
    def _dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def integrity_check(self) -> list[str]:
        with self._connect() as conn:
            return [str(row[0]) for row in conn.execute("PRAGMA integrity_check")]

    def schema_version(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    def backup_to(self, destination: str | os.PathLike[str]) -> Path:
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as source:
            dest = sqlite3.connect(str(target))
            try:
                source.backup(dest)
            finally:
                dest.close()
        return target

    def collection_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM collection_runs ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)
            ).fetchall()
            return [dict(row) for row in rows]

    def record_collection_run(
        self, *, status: str, message: str, adapter: str,
        fetched_count: int = 0, inserted_count: int = 0, duplicate_count: int = 0,
    ) -> None:
        """Persist one collector attempt, including failures, for the status screen."""
        if status not in {"success", "partial", "failed"}:
            raise ValueError("status must be success, partial, or failed")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO collection_runs
                   (finished_at, status, message, adapter, fetched_count,
                    inserted_count, duplicate_count)
                   VALUES (CURRENT_TIMESTAMP, ?, ?, ?, ?, ?, ?)""",
                (status, str(message)[:2000], str(adapter)[:200],
                 int(fetched_count), int(inserted_count), int(duplicate_count)),
            )

    def collector_lease_status(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM collector_leases WHERE lease_name = 'collector' "
                "AND expires_at > CURRENT_TIMESTAMP"
            ).fetchone()
            return self._dict(row)

    def list_stores(self) -> list[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                f"SELECT DISTINCT store FROM snapshots WHERE {_MEASURED_SOURCE_SQL} ORDER BY store"
            )]

    def list_machines(self, store: str) -> list[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                f"SELECT DISTINCT machine FROM snapshots WHERE store=? AND {_MEASURED_SOURCE_SQL} ORDER BY machine", (store,)
            )]

    def list_units(self, store: str, machine: str) -> list[int]:
        with self._connect() as conn:
            return [int(r[0]) for r in conn.execute(
                f"SELECT DISTINCT unit_no FROM snapshots WHERE store=? AND machine=? AND {_MEASURED_SOURCE_SQL} ORDER BY unit_no",
                (store, machine),
            )]

    def latest_per_unit(self, store: str, machine: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(f"""
                SELECT s.* FROM snapshots s
                JOIN (
                    SELECT unit_no, MAX(id) AS latest_id FROM snapshots
                    WHERE store=? AND machine=? AND {_MEASURED_SOURCE_SQL} GROUP BY unit_no
                ) latest ON latest.latest_id=s.id
                ORDER BY s.unit_no
            """, (store, machine)).fetchall()
            return [dict(row) for row in rows]

    def query_snapshots(
        self, store: str, machine: str, unit_no: int, limit: int = 1000
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(f"""
                SELECT * FROM snapshots
                WHERE store=? AND machine=? AND unit_no=? AND {_MEASURED_SOURCE_SQL}
                ORDER BY id DESC LIMIT ?
            """, (store, machine, int(unit_no), max(1, int(limit)))).fetchall()
            return [dict(row) for row in rows]

    def latest_daily_snapshots(self, store: str, machine: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(f"""
                SELECT s.* FROM snapshots s
                JOIN (
                    SELECT unit_no, business_date, MAX(id) AS latest_id
                    FROM snapshots WHERE store=? AND machine=? AND {_MEASURED_SOURCE_SQL}
                    GROUP BY unit_no, business_date
                ) latest ON latest.latest_id=s.id
                ORDER BY s.business_date, s.unit_no
            """, (store, machine)).fetchall()
            return [dict(row) for row in rows]

    def quality_summary(self, store: str, machine: str) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM snapshots WHERE store=? AND machine=? AND {_MEASURED_SOURCE_SQL}", (store, machine)
            ).fetchall()
        total = len(rows)
        fields = {}
        for field in _FIELDS:
            known = sum(row[field] is not None for row in rows)
            fields[field] = {"known": known, "missing": total - known}
        latest = max((row["observed_at"] for row in rows), default=None)
        units = len({row["unit_no"] for row in rows})
        return {"total_rows": total, "units": units, "fields": fields,
                "latest_observed_at": latest}

    @staticmethod
    def _event_hash(record: dict[str, Any]) -> str:
        payload = {key: record.get(key) for key in (
            "source", "store", "machine", "unit_no", "business_date", "observed_at", *_FIELDS
        )}
        payload["raw_data"] = record.get("raw_data")
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    @staticmethod
    def _normalize_snapshot(record: dict[str, Any]) -> dict[str, Any]:
        required = ("source", "store", "machine", "unit_no", "business_date", "observed_at")
        missing = [key for key in required if record.get(key) in (None, "")]
        if missing:
            raise ValueError("Missing required fields: " + ", ".join(missing))
        unit = record["unit_no"]
        if isinstance(unit, bool) or int(unit) != unit or int(unit) < 0:
            raise ValueError("unit_no must be a non-negative integer")
        normalized = dict(record)
        normalized["unit_no"] = int(unit)
        for field in ("games", "diff", "bb", "rb", "art", "max_medals", "total_starts"):
            value = normalized.get(field)
            if value is not None:
                if isinstance(value, bool) or int(value) != value:
                    raise ValueError(f"{field} must be an integer or None")
                normalized[field] = int(value)
        for field in ("combined_probability", "art_probability", "payout_rate"):
            value = normalized.get(field)
            if value is not None:
                number = float(value)
                if number != number or number in (float("inf"), float("-inf")):
                    raise ValueError(f"{field} must be finite or None")
                normalized[field] = number
        return normalized

    def save_snapshots(self, records: list[dict[str, Any]]) -> dict[str, int]:
        """Validate and persist a complete import batch atomically."""
        normalized_records = [self._normalize_snapshot(record) for record in records]
        columns = ("source", "store", "machine", "unit_no", "business_date", "observed_at",
                   *_FIELDS, "raw_data", "event_hash")
        inserted = 0
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for normalized in normalized_records:
                event_hash = self._event_hash(normalized)
                values = [normalized.get(k) for k in columns]
                values[-1] = event_hash
                if isinstance(values[-2], (dict, list)):
                    values[-2] = json.dumps(values[-2], ensure_ascii=False, sort_keys=True)
                cursor = conn.execute(
                    f"INSERT OR IGNORE INTO snapshots ({','.join(columns)}) "
                    f"VALUES ({','.join('?' for _ in columns)})", values
                )
                inserted += cursor.rowcount
        return {"inserted": inserted, "duplicates": len(normalized_records) - inserted}

    def save_snapshot(self, record: dict[str, Any]) -> bool:
        """Persist one snapshot; return False when the event already exists."""
        return self.save_snapshots([record])["inserted"] == 1
