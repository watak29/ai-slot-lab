import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from storage import Database
from mcp_server import (
    read_daily_machine_history,
    read_lab_catalog,
    read_latest_machine,
    read_unit_history,
)


class MCPReadOnlyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "slot.sqlite3")
        self.db = Database(self.db_path)
        self.db.save_snapshots([
            {
                "source": "authorized-measured-fixture",
                "store": "test-store",
                "machine": "L東京喰種",
                "unit_no": 101,
                "business_date": "2026-11-29",
                "observed_at": "2026-11-29T10:00:00+09:00",
                "games": 1200,
                "diff": 350,
            },
            {
                "source": "public-estimated-sample",
                "store": "test-store",
                "machine": "L東京喰種",
                "unit_no": 102,
                "business_date": "2026-11-29",
                "observed_at": "2026-11-29T10:00:00+09:00",
                "games": 9000,
                "diff": 9999,
            },
        ])
        self.env = patch.dict(os.environ, {"AI_SLOT_LAB_DB": self.db_path})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_catalog_excludes_estimated_only_units(self):
        result = read_lab_catalog()
        self.assertEqual(result["stores"][0]["machines"], ["L東京喰種"])
        self.assertEqual(
            read_latest_machine("test-store", "L東京喰種")["count"], 1
        )

    def test_history_and_daily_history_exclude_estimated_rows(self):
        history = read_unit_history("test-store", "L東京喰種", 101, 10)
        self.assertEqual(history["count"], 1)
        daily = read_daily_machine_history("test-store", "L東京喰種")
        self.assertEqual(daily["count"], 1)
        self.assertEqual(daily["daily_observations"][0]["unit_no"], 101)

    def test_history_limit_is_bounded(self):
        result = read_unit_history("test-store", "L東京喰種", 101, 10000)
        self.assertEqual(result["count"], 1)

    def test_unknown_source_is_excluded_by_default(self):
        self.db.save_snapshot({
            "source": "slo-navi-public-page",
            "store": "test-store", "machine": "L東京喰種", "unit_no": 103,
            "business_date": "2026-11-29",
            "observed_at": "2026-11-29T11:00:00+09:00", "diff": 8888,
        })
        result = read_latest_machine("test-store", "L東京喰種")
        self.assertEqual([row["unit_no"] for row in result["units"]], [101])

    def test_mcp_database_is_read_only_and_missing_file_fails(self):
        from mcp_server import _db
        self.assertTrue(_db().read_only)
        missing = str(Path(self.temp.name) / "missing.sqlite3")
        with patch.dict(os.environ, {"AI_SLOT_LAB_DB": missing}):
            with self.assertRaises(FileNotFoundError):
                _db()


if __name__ == "__main__":
    unittest.main()
