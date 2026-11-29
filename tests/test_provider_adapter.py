import csv
import tempfile
import unittest
from pathlib import Path

from provider_adapter import is_estimated_source, read_csv_records


class ProviderAdapterValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "sample.csv"

    def tearDown(self):
        self.temp.cleanup()

    def write(self, headers, row):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerow(row)

    def test_estimated_sources_are_classified_and_live_sources_are_not(self):
        self.assertTrue(is_estimated_source("pekasen-public-estimated"))
        self.assertTrue(is_estimated_source("sample-data"))
        self.assertTrue(is_estimated_source("推定値"))
        self.assertTrue(is_estimated_source("台DATAONLINE-authorized-export"))
        self.assertFalse(is_estimated_source("manual-authorized-fixture"))

    def test_valid_timezone_aware_record_is_normalized(self):
        headers = [
            "source", "store", "machine", "unit_no", "business_date",
            "observed_at", "games", "diff",
        ]
        self.write(headers, [
            "authorized", "store", "L東京喰種", "501", "2026-11-29",
            "2026-11-29T22:00:00+09:00", "4000", "1200",
        ])
        records = list(read_csv_records(self.path))
        self.assertEqual(records[0]["business_date"], "2026-11-29")
        self.assertEqual(records[0]["unit_no"], 501)
        self.assertEqual(records[0]["games"], 4000)

    def test_invalid_business_date_is_rejected(self):
        headers = [
            "source", "store", "machine", "unit_no", "business_date",
            "observed_at",
        ]
        self.write(headers, [
            "authorized", "store", "L東京喰種", "501", "2026/11/29",
            "2026-11-29T22:00:00+09:00",
        ])
        with self.assertRaisesRegex(ValueError, "business_date"):
            list(read_csv_records(self.path))

    def test_timezone_naive_observation_is_rejected(self):
        headers = [
            "source", "store", "machine", "unit_no", "business_date",
            "observed_at",
        ]
        self.write(headers, [
            "authorized", "store", "L東京喰種", "501", "2026-11-29",
            "2026-11-29T22:00:00",
        ])
        with self.assertRaisesRegex(ValueError, "timezone"):
            list(read_csv_records(self.path))

    def test_duplicate_headers_are_rejected(self):
        headers = [
            "source", "store", "machine", "unit_no", "business_date",
            "observed_at", "games", "games",
        ]
        self.write(headers, [
            "authorized", "store", "L東京喰種", "501", "2026-11-29",
            "2026-11-29T22:00:00+09:00", "4000", "5000",
        ])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            list(read_csv_records(self.path))


if __name__ == "__main__":
    unittest.main()
