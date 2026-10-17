"""Sync: one fetch run, end to end.

Orchestrates fetcher → decoder → store for a window: count, split, query, decode, upsert,
and record the run. Contains no HTTP, parsing or SQL of its own.
"""

from __future__ import annotations

from dataclasses import dataclass

from quakelog.fetcher import Filters, UsgsClient, Window
from quakelog.store import EventStore


@dataclass(frozen=True)
class RunReport:
    run_id: int
    queries: int
    received: int
    inserted: int
    updated: int
    unchanged: int
    rejected: int


def run_fetch(client: UsgsClient, store: EventStore, window: Window, filters: Filters) -> RunReport:
    """Fetch every event in `window` into `store` as one recorded run (requirements 1–5)."""
    raise NotImplementedError("M1: requirements 1, 4, 5")
