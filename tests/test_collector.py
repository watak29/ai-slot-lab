import csv
import tempfile
import unittest
from pathlib import Path

from collector import run_once
from storage import Database


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inbox = self.root / "inbox"
        self.processed = self.root / "processed"
        self.failed = self.root / "failed"
        self.db_path = str(self.root / "slot.sqlite3")
        self.inbox.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def write_csv(self, name, rows, headers=None):
        path = self.inbox / name
        columns = headers or [
            "source", "store", "machine", "unit_no", "business_date",
            "observed_at", "games", "diff",
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def valid_row(self, **changes):
        row = {
            "source": "manual-authorized-fixture",
            "store": "test-store",
            "machine": "L東京喰種",
            "unit_no": 501,
            "business_date": "2026-11-29",
            "observed_at": "2026-11-29T22:00:00+09:00",
            "games": 4000,
            "diff": 1200,
        }
        row.update(changes)
        return row

    def test_successful_import_moves_file_and_records_run(self):
        self.write_csv("daily.csv", [self.valid_row()])
        result = run_once(self.db_path, str(self.inbox), str(self.processed), str(self.failed))
        self.assertEqual(result["inserted"], 1)
        self.assertFalse((self.inbox / "daily.csv").exists())
        self.assertTrue((self.processed / "daily.csv").exists())
        db = Database(self.db_path)
        self.assertEqual(len(db.query_snapshots("test-store", "L東京喰種", 501)), 1)
        self.assertEqual(db.collection_runs()[0]["status"], "success")

    def test_invalid_file_is_quarantined_and_does_not_block_next_file(self):
        self.write_csv("a_bad.csv", [self.valid_row(games="not-a-number")])
        self.write_csv("b_good.csv", [self.valid_row(unit_no=502)])
        result = run_once(self.db_path, str(self.inbox), str(self.processed), str(self.failed))
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(result["failed_files"], 1)
        self.assertTrue((self.failed / "a_bad.csv").exists())
        self.assertTrue((self.processed / "b_good.csv").exists())
        statuses = {row["status"] for row in Database(self.db_path).collection_runs()}
        self.assertEqual(statuses, {"success", "failed"})

    def test_existing_processed_file_is_never_overwritten(self):
        self.processed.mkdir()
        original = self.processed / "daily.csv"
        original.write_text("keep this", encoding="utf-8")
        self.write_csv("daily.csv", [self.valid_row()])
        run_once(self.db_path, str(self.inbox), str(self.processed), str(self.failed))
        self.assertEqual(original.read_text(encoding="utf-8"), "keep this")
        self.assertEqual(len(list(self.processed.glob("daily_*.csv"))), 1)


if __name__ == "__main__":
    unittest.main()
