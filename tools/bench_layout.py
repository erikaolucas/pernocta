"""How long layout takes (ADR 0022 §8), on synthetic projects' views.

    uv run python tools/bench_layout.py

Budgets: a scene of 50 boxes measured, grown and routed within 50 ms; one element placed
incrementally within 20 ms; a view of 50 boxes laid out within 500 ms.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from synthetic import synthetic_project

from pernocta import api

ACTOR = api.Actor("person", "bench")


def millis(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def bench(size: int) -> str:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "repo"
        synthetic_project(root, size, seed=size, depth=1)  # every element at the top
        session = api.open_project(root, Path(directory) / "packs")
        start = time.perf_counter()
        view = session.enter(None, ACTOR).view.id
        laid = millis(start)
        session.scene(view)
        start = time.perf_counter()
        scene = session.scene(view).scene
        scened = millis(start)
        boxes = len(scene["boxes"])
        start = time.perf_counter()
        session.create("element", {"name": "added"}, actor=ACTOR, view=view)
        placed = millis(start)
        metrics = scene["metrics"]
    return (
        f"{boxes:4} boxes: laid out {laid:7.0f} ms, scene {scened:6.0f} ms, "
        f"create and place one {placed:6.0f} ms; crossings {metrics['crossings']}, "
        f"length outliers {metrics['length_outliers']}, violations {metrics['violations']}"
    )


def main() -> None:
    for size in (20, 50):
        print(bench(size))


if __name__ == "__main__":
    main()
