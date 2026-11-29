"""Authorized file-drop adapter for provider-exported CSV data.

This adapter performs no website access, login, scraping, or API calls.
Place CSV files exported through a provider-approved method in the inbox.
"""
from __future__ import annotations

import csv
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

INTEGER_FIELDS = ("unit_no", "games", "diff", "bb", "rb", "art", "max_medals", "total_starts")
FLOAT_FIELDS = ("combined_probability", "art_probability", "payout_rate")
REQUIRED_FIELDS = ("source", "store", "machine", "unit_no", "business_date", "observed_at")
OPTIONAL_FIELDS = set(INTEGER_FIELDS[1:] + FLOAT_FIELDS)


def _number(value: str | None, field: str, integer: bool) -> int | float | None:
    if value is None or value.strip() == "":
        return None
    number = float(value.strip())
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"{field}: finite number required")
    if integer:
        if not number.is_integer():
            raise ValueError(f"{field}: integer required")
        return int(number)
    return number


def read_csv_records(path: str | Path) -> Iterator[dict[str, Any]]:
    """Yield normalized snapshots from a CSV with documented column names."""
    csv_path = Path(path)
    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        header_list = reader.fieldnames or []
        headers = set(header_list)
        if len(header_list) != len(headers):
            raise ValueError("CSV contains duplicate column names")
        missing = [field for field in REQUIRED_FIELDS if field not in headers]
        if missing:
            raise ValueError("CSV missing required columns: " + ", ".join(missing))
        for line_number, row in enumerate(reader, start=2):
            record: dict[str, Any] = dict(row)
            for field in REQUIRED_FIELDS:
                value = row.get(field)
                if value is None or not value.strip():
                    raise ValueError(f"line {line_number}: {field} is required")
                record[field] = value.strip()
            try:
                date.fromisoformat(record["business_date"])
            except ValueError as exc:
                raise ValueError(
                    f"line {line_number}: business_date must use YYYY-MM-DD"
                ) from exc
            try:
                observed = datetime.fromisoformat(record["observed_at"])
            except ValueError as exc:
                raise ValueError(
                    f"line {line_number}: observed_at must be an ISO 8601 datetime"
                ) from exc
            if observed.tzinfo is None or observed.utcoffset() is None:
                raise ValueError(
                    f"line {line_number}: observed_at must include a timezone offset"
                )
            for field in INTEGER_FIELDS:
                record[field] = _number(row.get(field), field, True)
            for field in FLOAT_FIELDS:
                record[field] = _number(row.get(field), field, False)
            record["raw_data"] = json.dumps(row, ensure_ascii=False, sort_keys=True)
            yield record


def collect_from_drop_folder(
    inbox: str | Path | None = None,
    processed: str | Path | None = None,
) -> dict[str, int]:
    """Read CSV files from a local drop folder; move only fully imported files."""
    root = Path(inbox or os.environ.get("AI_SLOT_LAB_INBOX", "data/inbox"))
    done = Path(processed or os.environ.get("AI_SLOT_LAB_PROCESSED", "data/processed"))
    root.mkdir(parents=True, exist_ok=True)
    done.mkdir(parents=True, exist_ok=True)
    counts = {"files": 0, "records": 0, "failed_files": 0}
    for path in sorted(root.glob("*.csv")):
        try:
            # Parse the complete file before the caller persists any rows.
            records = list(read_csv_records(path))
            yield path, records, counts
        except Exception:
            counts["failed_files"] += 1
            raise
    return counts



def is_estimated_source(source: str | None) -> bool:
    """Identify explicitly estimated/demo sources that must not enter measured-data views."""
    normalized = (source or "").strip().casefold().replace("_", "-")
    markers = ("estimated", "estimate", "sample", "demo", "仮データ", "推定")
    return any(marker in normalized for marker in markers)
