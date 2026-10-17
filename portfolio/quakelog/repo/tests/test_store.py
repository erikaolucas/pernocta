from __future__ import annotations

from pathlib import Path

from quakelog.store import EventStore


def test_init_schema_creates_tables_and_is_idempotent(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "q.sqlite3")
    try:
        store.init_schema()
        store.init_schema()
        assert store.table_names() == ["events", "runs"]
    finally:
        store.close()
