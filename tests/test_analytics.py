import unittest

from analytics import summarize_daily_machine


class DailyMachineSummaryTests(unittest.TestCase):
    def test_aggregates_latest_unit_rows_and_excludes_missing_values(self):
        rows = [
            {"business_date": "2026-11-28", "unit_no": 1, "diff": 100, "games": 4000},
            {"business_date": "2026-11-28", "unit_no": 2, "diff": -50, "games": None},
            {"business_date": "2026-11-28", "unit_no": 3, "diff": None, "games": 2000},
        ]
        result = summarize_daily_machine(rows)
        self.assertEqual(result, [{
            "business_date": "2026-11-28",
            "units": 3,
            "diff_known_units": 2,
            "average_diff": 25.0,
            "positive_units": 1,
            "positive_rate": 0.5,
            "average_games": 3000.0,
            "total_games": 6000.0,
        }])

    def test_sorts_dates_and_handles_all_missing_metrics(self):
        rows = [
            {"business_date": "2026-11-29", "unit_no": 1, "diff": None, "games": None},
            {"business_date": "2026-11-27", "unit_no": 1, "diff": None, "games": None},
        ]
        result = summarize_daily_machine(rows)
        self.assertEqual([row["business_date"] for row in result],
                         ["2026-11-27", "2026-11-29"])
        self.assertIsNone(result[0]["average_diff"])
        self.assertIsNone(result[0]["positive_rate"])
        self.assertIsNone(result[0]["average_games"])


if __name__ == "__main__":
    unittest.main()
