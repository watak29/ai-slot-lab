import tempfile
import unittest
from pathlib import Path

from provider_adapter import read_csv_records
from collector import run_once


class CsvAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inbox = self.root / "inbox"
        self.processed = self.root / "processed"
        self.inbox.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def write_csv(self, name="export.csv"):
        path = self.inbox / name
        path.write_text(
            "source,store,machine,unit_no,business_date,observed_at,games,diff,payout_rate\n"
            "licensed-export,スーパーコスモプレミアム茨木インター店,L test,501,2026-11-28,"
            "2026-11-28T22:30:00+09:00,1234,-250,98.7\n",
            encoding="utf-8",
        )
        return path

    def test_normalizes_numeric_fields_and_keeps_unknowns_null(self):
        path = self.write_csv()
        row = next(read_csv_records(path))
        self.assertEqual(row["unit_no"], 501)
        self.assertEqual(row["games"], 1234)
        self.assertEqual(row["diff"], -250)
        self.assertEqual(row["payout_rate"], 98.7)
        self.assertIsNone(row["bb"])

    def test_imports_then_moves_file_and_deduplicates_on_repeat(self):
        self.write_csv()
        db_path = str(self.root / "slot.sqlite3")
        first = run_once(db_path, str(self.inbox), str(self.processed))
        self.assertEqual(first["inserted"], 1)
        self.assertTrue((self.processed / "export.csv").exists())
        second = run_once(db_path, str(self.inbox), str(self.processed))
        self.assertEqual(second["records"], 0)

    def test_rejects_missing_required_column(self):
        path = self.inbox / "bad.csv"
        path.write_text("store,machine\nA,B\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            list(read_csv_records(path))

    def test_rejects_fractional_unit_number(self):
        path = self.write_csv()
        text = path.read_text(encoding="utf-8").replace(",501,", ",501.5,")
        path.write_text(text, encoding="utf-8")
        with self.assertRaises(ValueError):
            list(read_csv_records(path))


if __name__ == "__main__":
    unittest.main()
