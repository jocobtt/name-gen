"""Delete sessions with no activity for N days, including their logged impressions, traces and events.

Usage (from api/):
    uv run python src/scripts/purge_old_sessions.py --days 90 --dry-run
    uv run python src/scripts/purge_old_sessions.py --days 90

The database holds the names parents were shown and reacted to, so it is user data; run this on a schedule
to enforce a retention window. A single user can erase their own data any time with DELETE /sessions/{id}.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session  # noqa: E402

from db import delete_session_data, engine, stale_session_ids  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, required=True, help="delete sessions idle for longer than this")
    ap.add_argument("--dry-run", action="store_true", help="list what would be deleted, delete nothing")
    args = ap.parse_args()
    with Session(engine) as db:
        ids = stale_session_ids(db, args.days)
        print(f"{len(ids)} session(s) idle for more than {args.days:g} days")
        if args.dry_run:
            return
        total = 0
        for sid in ids:
            total += sum(delete_session_data(db, sid).values())
        print(f"deleted {total} rows")


if __name__ == "__main__":
    main()
