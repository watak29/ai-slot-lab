"""Import provider-authorized CSV exports from a local inbox.

No website access, login, scraping, or API calls are performed here.
"""
from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from provider_adapter import read_csv_records
from storage import Database


def _move_without_overwrite(source: Path, folder: Path) -> Path:
    """Move a file into a destination folder without replacing an older export."""
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / source.name
    if destination.exists():
        destination = folder / f"{source.stem}_{int(time.time() * 1000)}{source.suffix}"
    shutil.move(str(source), str(destination))
    return destination


def run_once(
    db_path: str, inbox: str, processed: str, failed: str = "data/failed"
) -> dict[str, int]:
    db = Database(db_path)
    inbox_path = Path(inbox)
    inbox_path.mkdir(parents=True, exist_ok=True)
    processed_path = Path(processed)
    failed_path = Path(failed)
    summary = {
        "files": 0, "records": 0, "inserted": 0,
        "duplicates": 0, "failed_files": 0,
    }

    for path in sorted(inbox_path.glob("*.csv")):
        try:
            records = list(read_csv_records(path))
            if not records:
                raise ValueError("CSVにデータ行がありません")
            batch = db.save_snapshots(records)
            _move_without_overwrite(path, processed_path)
            summary["files"] += 1
            summary["records"] += len(records)
            summary["inserted"] += batch["inserted"]
            summary["duplicates"] += batch["duplicates"]
            db.record_collection_run(
                status="success", message=f"{path.name}: imported",
                adapter="authorized_csv_drop", fetched_count=len(records),
                inserted_count=batch["inserted"], duplicate_count=batch["duplicates"],
            )
        except Exception as exc:
            summary["failed_files"] += 1
            try:
                _move_without_overwrite(path, failed_path)
            except OSError:
                # Keep the original in the inbox if quarantine cannot be completed.
                pass
            db.record_collection_run(
                status="failed",
                message=f"{path.name}: {type(exc).__name__}: {exc}",
                adapter="authorized_csv_drop",
            )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import provider-authorized CSV exports; no external site access."
    )
    parser.add_argument("--once", action="store_true", help="run one import cycle")
    parser.add_argument("--interval", type=int, default=300, help="poll interval in seconds")
    parser.add_argument("--db", default="data/ai_slot_lab.sqlite3")
    parser.add_argument("--inbox", default="data/inbox")
    parser.add_argument("--processed", default="data/processed")
    parser.add_argument("--failed", default="data/failed")
    args = parser.parse_args()
    if args.interval < 10:
        parser.error("--interval must be at least 10 seconds")
    while True:
        result = run_once(args.db, args.inbox, args.processed, args.failed)
        print(result, flush=True)
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
