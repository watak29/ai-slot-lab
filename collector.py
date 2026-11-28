"""Poll an authorized local CSV drop folder and persist imported snapshots."""
from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from provider_adapter import collect_from_drop_folder
from storage import Database


def run_once(db_path: str, inbox: str, processed: str) -> dict[str, int]:
    db = Database(db_path)
    summary = {"files": 0, "records": 0, "inserted": 0, "duplicates": 0, "failed_files": 0}
    for path, records, _ in collect_from_drop_folder(inbox, processed):
        inserted = 0
        try:
            for record in records:
                if db.save_snapshot(record):
                    inserted += 1
            destination = Path(processed) / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(destination))
            summary["files"] += 1
            summary["records"] += len(records)
            summary["inserted"] += inserted
            summary["duplicates"] += len(records) - inserted
        except Exception:
            summary["failed_files"] += 1
            raise
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Import provider-authorized CSV exports.")
    parser.add_argument("--once", action="store_true", help="run one import cycle")
    parser.add_argument("--interval", type=int, default=300, help="poll interval in seconds")
    parser.add_argument("--db", default="data/ai_slot_lab.sqlite3")
    parser.add_argument("--inbox", default="data/inbox")
    parser.add_argument("--processed", default="data/processed")
    args = parser.parse_args()
    if args.interval < 10:
        parser.error("--interval must be at least 10 seconds")
    while True:
        result = run_once(args.db, args.inbox, args.processed)
        print(result, flush=True)
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
