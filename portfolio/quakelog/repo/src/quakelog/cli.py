"""CLI: the operator's interface. Parses arguments and calls the other parts; no logic."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from quakelog.fetcher import Filters, UsgsClient, Window
from quakelog.store import EventStore
from quakelog.sync import run_fetch

DEFAULT_DB = Path("quakelog.sqlite3")


def _utc_date(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quakelog", description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database file")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="create the database")

    fetch = commands.add_parser("fetch", help="fetch events for a time window")
    fetch.add_argument("--start", type=_utc_date, required=True, help="ISO date or time (UTC)")
    fetch.add_argument("--end", type=_utc_date, required=True, help="ISO date or time (UTC)")
    fetch.add_argument("--min-mag", type=float, default=None)
    fetch.add_argument("--include-deleted", action="store_true")

    commands.add_parser("runs", help="list past fetch runs")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = EventStore(args.db)
    try:
        if args.command == "init":
            store.init_schema()
            print(f"initialised {args.db}")
            return 0
        if args.command == "fetch":
            report = run_fetch(
                UsgsClient(),
                store,
                Window(args.start, args.end),
                Filters(min_magnitude=args.min_mag, include_deleted=args.include_deleted),
            )
            print(report)
            return 0
        if args.command == "runs":
            raise NotImplementedError("M2: requirement 5")
        return 2
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
