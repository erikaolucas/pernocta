"""How long a session takes, fresh and cached, on synthetic projects (phase 3, 3b).

uv run python tools/bench_session.py
"""

from __future__ import annotations

import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from synthetic import synthetic_project

from pernocta import api


def timed(operation: Callable[[], object], repeat: int = 5) -> float:
    start = time.perf_counter()
    for _ in range(repeat):
        operation()
    return (time.perf_counter() - start) / repeat * 1000


def bench(size: int) -> str:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "repo"
        packs = Path(directory) / "packs"
        pernocta = synthetic_project(root, size, seed=size)
        fresh = timed(lambda: api.open_project(root, packs).check(), 3)
        session = api.open_project(root, packs)
        session.check()
        cached = timed(session.check)
        elements = pernocta / "model" / "elements.toml"
        text = elements.read_text("utf-8")

        def edit_then_check() -> None:
            elements.write_text(text + "\n", "utf-8")
            session.check()
            elements.write_text(text, "utf-8")
            session.check()

        edited = timed(edit_then_check, 3) / 2
    return (
        f"{size:5} elements: fresh {fresh:7.1f} ms, cached {cached:6.2f} ms, "
        f"after a one-file edit {edited:7.1f} ms"
    )


def main() -> None:
    for size in (100, 1000):
        print(bench(size))


if __name__ == "__main__":
    main()
