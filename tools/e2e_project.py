"""A project for the web app's end-to-end tests (web/scripts/e2e-server.mjs).

    uv run python tools/e2e_project.py <directory> example|synthetic

`example` is a copy of the spec example. `synthetic` is a seeded project of 300 elements
whose root view draws them all, laid out: the panning budget's view (ADR 0024 §9).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from synthetic import synthetic_project  # noqa: E402

from pernocta import api  # noqa: E402

EXAMPLE = ROOT / "docs" / "spec" / "examples" / "records"
ACTOR = api.Actor("person", "e2e")


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("example", "synthetic"):
        print("usage: tools/e2e_project.py <directory> example|synthetic", file=sys.stderr)
        return 2
    target, kind = Path(argv[0]), argv[1]
    if kind == "example":
        for part in ("pernocta", "src"):
            shutil.copytree(EXAMPLE / part, target / part)
        return 0
    synthetic_project(target, 300, seed=3, depth=3)
    session = api.open_project(target, target / "packs")
    view = session.enter(None, ACTOR).view.id
    session.update(view, {"depth": 3}, actor=ACTOR)
    session.layout(view, actor=ACTOR)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
