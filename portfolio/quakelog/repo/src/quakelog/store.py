"""Event store: the only code that talks SQL.

Upserts events (newer `updated` wins) and records fetch runs. A run's writes happen in one
transaction, so a failed run leaves the database unchanged (requirement 4).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from quakelog.decoder import Event


@dataclass(frozen=True)
class UpsertStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0


class EventStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._conn = sqlite3.connect(path)
        self._conn.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self._conn.close()

    def init_schema(self) -> None:
        """Create the tables if they don't exist yet. Safe to run more than once."""
        schema = files("quakelog").joinpath("schema.sql").read_text(encoding="utf-8")
        with self._conn:
            self._conn.executescript(schema)

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        """One run's writes: committed together, or rolled back together."""
        with self._conn:
            yield self._conn

    def upsert(self, conn: sqlite3.Connection, events: Iterable[Event]) -> UpsertStats:
        """Insert new events; replace stored ones whose upstream `updated` is newer (req. 2).

        How `status = 'deleted'` is handled is an open decision (requirement 8).
        """
        raise NotImplementedError("M1: requirements 2, 8")

    def table_names(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
        return [name for (name,) in rows]
