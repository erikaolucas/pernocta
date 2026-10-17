from __future__ import annotations

from pathlib import Path

from quakelog.cli import build_parser, main


def test_init_creates_database(tmp_path: Path) -> None:
    db = tmp_path / "q.sqlite3"
    assert main(["--db", str(db), "init"]) == 0
    assert db.exists()


def test_fetch_arguments_parse_as_utc() -> None:
    args = build_parser().parse_args(["fetch", "--start", "2026-10-01", "--end", "2026-10-02"])
    assert args.start.tzinfo is not None
    assert args.end > args.start
