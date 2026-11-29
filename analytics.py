"""Machine-level summaries derived only from saved observations."""
from __future__ import annotations

from collections import defaultdict
from typing import Any


def summarize_daily_machine(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate the latest saved observation per unit and business date.

    Rows are expected from Database.latest_daily_snapshots(), which already
    keeps only the last observation for each unit/date pair.
    Missing values are excluded rather than treated as zero.
    """
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["business_date"])].append(row)

    summaries: list[dict[str, Any]] = []
    for business_date in sorted(grouped):
        day = grouped[business_date]
        diffs = [float(row["diff"]) for row in day if row.get("diff") is not None]
        games = [float(row["games"]) for row in day if row.get("games") is not None]
        positive = sum(value > 0 for value in diffs)
        summaries.append({
            "business_date": business_date,
            "units": len(day),
            "diff_known_units": len(diffs),
            "average_diff": sum(diffs) / len(diffs) if diffs else None,
            "positive_units": positive,
            "positive_rate": positive / len(diffs) if diffs else None,
            "average_games": sum(games) / len(games) if games else None,
            "total_games": sum(games) if games else None,
        })
    return summaries
