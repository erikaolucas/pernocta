"""Write the shared fixtures of scene differences (ADR 0024 §4).

    uv run python tools/scene_fixtures.py

Each fixture in `tests/fixtures/scene-differences/` is a scene of the spec example before
and after a change, and their difference. `tests/test_api_schemas.py` checks them against
`pernocta.views.diff`, and `web/tests/unit/scene.test.ts` against the web app's
`applyDifference`. Run this again when the scene's format changes, and commit the result.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from conftest import copy_example  # noqa: E402

from pernocta import api  # noqa: E402
from pernocta.views.diff import difference  # noqa: E402

PACKS = ROOT / "tests" / "packs" / "quakelog"
OUT = ROOT / "tests" / "fixtures" / "scene-differences"
PERSON = api.Actor("person", "fixtures")

type Change = Callable[[api.Session, str], str | None]  # makes a change; the mode after it


def _add(session: api.Session, view: str) -> None:
    session.create(
        "element", {"name": "parser", "parents": ["quakelog"]}, actor=PERSON, view=view, at=(1, 3)
    )


def _cluster(session: api.Session, view: str) -> None:
    a = session.create("element", {"name": "a", "parents": ["quakelog"]}, actor=PERSON, view=view)
    b = session.create("element", {"name": "b", "parents": ["quakelog"]}, actor=PERSON, view=view)
    parents = [a.created[0].id, b.created[0].id]
    session.create("element", {"name": "both", "parents": parents}, actor=PERSON, view=view)
    session.layout(view, actor=PERSON)


def _remove(session: api.Session, view: str) -> None:
    child = next(
        b["element"]
        for b in session.scene(view, "centered").scene["boxes"]
        if not b["frame"] and session.get(b["element"]).record.get("parents")
    )
    session.remove(child, PERSON)


def _move(session: api.Session, view: str) -> None:
    box = next(b for b in session.scene(view, "centered").scene["boxes"] if not b["frame"])
    rect = box["rect"]
    session.place(view, {box["element"]: (rect["x"] + 4, rect["y"] + 2)}, "centered", PERSON)


CHANGES: dict[str, tuple[Callable[[api.Session, str], None], str]] = {
    "01-add-element": (_add, "centered"),
    "02-cluster": (_cluster, "centered"),
    "03-remove-element": (_remove, "centered"),
    "04-move-box": (_move, "centered"),
    "05-mode-change": (lambda session, view: None, "focused"),
}


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, (change, mode) in CHANGES.items():
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            copy_example(root)
            session = api.open_project(root, PACKS)
            session.lock(PERSON)
            view = session.enter("quakelog", PERSON).view.id
            old = session.scene(view, "centered").scene
            change(session, view)
            new = session.scene(view, mode).scene  # type: ignore[arg-type]
            found = difference(old, new)
            assert found is not None, name
            fixture = {"old": old, "difference": found, "new": new}
            text = json.dumps(fixture, indent=1, ensure_ascii=False) + "\n"
            (OUT / f"{name}.json").write_text(text, encoding="utf-8")
            print(f"wrote {name}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
