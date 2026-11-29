import tempfile
import unittest
from pathlib import Path

from storage import Database


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "slot.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def sample(self, **changes):
        record = {
            "source": "manual-authorized-fixture",
            "store": "test-store",
            "machine": "test-machine",
            "unit_no": 101,
            "business_date": "2026-11-28",
            "observed_at": "2026-11-28T10:00:00+09:00",
            "games": 1200,
            "diff": None,
            "bb": 4,
            "rb": 3,
            "art": None,
        }
        record.update(changes)
        return record

    def test_first_snapshot_is_persisted(self):
        self.assertTrue(self.db.save_snapshot(self.sample()))
        self.assertEqual(len(self.db.query_snapshots("test-store", "test-machine", 101)), 1)

    def test_identical_event_is_deduplicated(self):
        record = self.sample()
        self.assertTrue(self.db.save_snapshot(record))
        self.assertFalse(self.db.save_snapshot(record))
        self.assertEqual(len(self.db.query_snapshots("test-store", "test-machine", 101)), 1)

    def test_changed_observation_is_kept_as_history(self):
        self.assertTrue(self.db.save_snapshot(self.sample()))
        self.assertTrue(self.db.save_snapshot(self.sample(
            observed_at="2026-11-28T10:05:00+09:00", games=1250
        )))
        self.assertEqual(len(self.db.query_snapshots("test-store", "test-machine", 101)), 2)

    def test_missing_measurement_remains_null(self):
        self.db.save_snapshot(self.sample())
        row = self.db.latest_per_unit("test-store", "test-machine")[0]
        self.assertIsNone(row["diff"])
        self.assertIsNone(row["art"])

    def test_fractional_unit_number_is_rejected(self):
        with self.assertRaises(ValueError):
            self.db.save_snapshot(self.sample(unit_no=101.5))

    def test_non_finite_numeric_value_is_rejected(self):
        with self.assertRaises(ValueError):
            self.db.save_snapshot(self.sample(payout_rate=float("nan")))

    def test_daily_summary_uses_last_snapshot_per_unit(self):
        self.db.save_snapshot(self.sample(diff=100))
        self.db.save_snapshot(self.sample(
            observed_at="2026-11-28T10:05:00+09:00", games=1300, diff=250
        ))
        daily = self.db.latest_daily_snapshots("test-store", "test-machine")
        self.assertEqual(len(daily), 1)
        self.assertEqual(daily[0]["diff"], 250)

    def test_estimated_rows_are_preserved_but_excluded_from_analysis(self):
        self.db.save_snapshot(self.sample(source="measured-provider", diff=120))
        self.db.save_snapshot(self.sample(
            source="pekasen-public-estimated", unit_no=102, diff=9999
        ))
        self.assertEqual(self.db.list_units("test-store", "test-machine"), [101])
        self.assertEqual(
            [row["unit_no"] for row in self.db.latest_per_unit("test-store", "test-machine")],
            [101],
        )
        self.assertEqual(self.db.query_snapshots("test-store", "test-machine", 102), [])
        self.assertEqual(
            self.db.quality_summary("test-store", "test-machine")["total_rows"], 1
        )
        with self.db._connect() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM snapshots WHERE source LIKE '%estimated%'"
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_quality_summary_counts_unknown_values(self):
        self.db.save_snapshot(self.sample())
        summary = self.db.quality_summary("test-store", "test-machine")
        self.assertEqual(summary["total_rows"], 1)
        self.assertEqual(summary["fields"]["diff"]["missing"], 1)
        self.assertEqual(summary["fields"]["diff"]["known"], 0)


    def test_batch_import_is_atomic_when_one_record_is_invalid(self):
        good = self.sample(unit_no=101)
        bad = self.sample(unit_no=102, games=1.5)
        with self.assertRaises(ValueError):
            self.db.save_snapshots([good, bad])
        self.assertEqual(
            self.db.query_snapshots("test-store", "test-machine", 101), []
        )

    def test_batch_import_reports_inserted_and_duplicate_rows(self):
        record = self.sample()
        result = self.db.save_snapshots([record, record])
        self.assertEqual(result, {"inserted": 1, "duplicates": 1})
        self.assertEqual(
            len(self.db.query_snapshots("test-store", "test-machine", 101)), 1
        )

    def test_integrity_and_backup(self):
        self.db.save_snapshot(self.sample())
        self.assertEqual(self.db.integrity_check(), ["ok"])
        backup = self.db.backup_to(Path(self.temp.name) / "backup.sqlite3")
        self.assertTrue(backup.exists())
        restored = Database(backup)
        self.assertEqual(len(restored.query_snapshots("test-store", "test-machine", 101)), 1)


if __name__ == "__main__":
    unittest.main()

# Regression suite for SQLite persistence and history behavior.
