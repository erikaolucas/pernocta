"""Scenes and the operations on views (ADR 0021 §3–§8, api.md §4.15), with phase 3's
stand-in layout (`pernocta.views.geometry`) until 3f."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from conftest import REPO, copy_example

from pernocta import api
from pernocta.cli import main
from pernocta.store import ModelStore

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
QUAKELOG = "E-8JRH24SB"


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    session.lock(PERSON)
    return session


def _boxes(scene: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {b["label"]: b for b in scene["boxes"]}


def _stored(session: api.Session, view: str) -> dict[str, tuple[int, int, int, int]]:
    model = ModelStore(session.dir).load().model
    return {b.element: (b.x, b.y, b.width, b.height) for b in model.views[view].boxes}


def test_entering_creates_a_pinned_primary_view(session: api.Session) -> None:
    entered = session.enter("quakelog", PERSON)
    assert entered.created and entered.write is not None
    view = entered.view.id
    record = session.get(view, depth=0).record
    assert (record["of"], record["primary"], record["depth"], record["name"]) == (
        QUAKELOG,
        True,
        1,
        "quakelog",
    )
    scene = session.scene(view).scene
    assert scene["mode"] == "centered"
    boxes = _boxes(scene)
    assert boxes["quakelog"]["frame"]
    # Every drawn element was laid out and stored when the view was created.
    assert all(not b["provisional"] for b in scene["boxes"])
    assert set(_stored(session, view)) == {b["element"] for b in scene["boxes"] if not b["frame"]}
    assert scene["metrics"]["violations"] == 0
    again = session.enter("quakelog", PERSON)
    assert (again.created, again.view.id) == (False, view)
    assert session.resolve("view:quakelog").id == view
    assert "S10" not in {f.code for f in session.check().findings}


def test_centered_and_focused_share_one_arrangement(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    centered = _boxes(session.scene(view).scene)
    focused = _boxes(session.scene(view, "focused").scene)
    assert "quakelog" not in focused
    for label, box in focused.items():
        inside = centered[label]["rect"]
        assert (inside["x"] - box["rect"]["x"], inside["y"] - box["rect"]["y"]) == (1, 3)
    first = session.scene(view).to_json()
    assert session.scene(view).to_json() == first  # deterministic
    json.dumps(first)


def test_the_root_view(session: api.Session) -> None:
    root = session.enter(None, PERSON)
    record = session.get(root.view.id, depth=0).record
    assert (record["name"], record["depth"], record.get("of")) == ("root", 1, None)
    scene = session.scene("view:root").scene
    assert scene["mode"] == "focused"
    # Instance roots are hidden by default (ADR 0017 §7, ADR 0021 §1).
    assert "usgs_exchange" not in _boxes(scene)


def test_new_elements_are_placed_in_a_view(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    root = session.enter(None, PERSON).view.id
    # Without a view: in the parent's primary view, in the same write.
    parser = session.create("element", {"name": "parser", "parents": ["quakelog"]}, actor=PERSON)
    assert [r.id for r in parser.updated] == [view]
    assert parser.created[0].id in _stored(session, view)
    # A top-level element goes into the root view.
    tool = session.create("element", {"name": "tool"}, actor=PERSON)
    assert tool.created[0].id in _stored(session, root)
    # In a given view, at a point in its scene.
    placed = session.create(
        "element", {"name": "cache", "parents": ["quakelog"]}, actor=PERSON, view=view, at=(31, 40)
    )
    x, y, _, _ = _stored(session, view)[placed.created[0].id]
    assert (x, y) == (30, 37)  # the frame's inside starts at (1, 3)
    assert _boxes(session.scene(view).scene)["cache"]["rect"]["x"] == 31
    with pytest.raises(api.UsageError, match="give the view"):
        session.create("element", {"name": "lost", "parents": ["operator"]}, at=(1, 1))


def test_place_moves_boxes_and_clusters(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    boxes = _boxes(session.scene(view).scene)
    sync = boxes["sync"]["rect"]
    session.place(view, {"quakelog.sync": (sync["x"] + 4, sync["y"] + 30)}, actor=PERSON)
    moved = _boxes(session.scene(view).scene)["sync"]["rect"]
    assert (moved["x"], moved["y"]) == (sync["x"] + 4, sync["y"] + 30)
    session.place(view, {"quakelog.sync": (-50, -50)}, actor=PERSON)
    clamped = _stored(session, view)
    assert clamped["E-4V92381F"][:2] == (0, 0)  # kept inside its container

    # Two parents that share a child form a cluster, and move together.
    a = (
        session.create("element", {"name": "a", "parents": ["quakelog"]}, actor=PERSON)
        .created[0]
        .id
    )
    b = (
        session.create("element", {"name": "b", "parents": ["quakelog"]}, actor=PERSON)
        .created[0]
        .id
    )
    session.create("element", {"name": "both", "parents": [a, b]}, actor=PERSON)
    scene = session.scene(view).scene
    assert scene["problems"]  # the stand-in can't arrange the overlap yet (3f)
    assert scene["metrics"]["violations"] == 0
    rects = _boxes(scene)
    session.place(
        view, {b: (rects["a"]["rect"]["x"] + 2, rects["a"]["rect"]["y"] + 2)}, actor=PERSON
    )
    arranged = session.scene(view).scene
    assert not arranged["problems"] and arranged["regions"]
    before = _boxes(arranged)
    session.place(
        view, {a: (before["a"]["rect"]["x"] + 10, before["a"]["rect"]["y"])}, actor=PERSON
    )
    after = _boxes(session.scene(view).scene)
    assert after["b"]["rect"]["x"] - before["b"]["rect"]["x"] == 10  # moved with a


def test_follow(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    same = session.follow(view, ["quakelog.sync"])
    assert same.same and same.view is not None and same.view.id == view
    inner = session.create(
        "element", {"name": "inner", "parents": ["quakelog.event_store"]}, actor=PERSON
    ).created[0]
    deeper = session.follow(view, [inner.id])
    # Inside the current element: its primary view, revealing the new element.
    assert deeper.view is not None and deeper.view.id == view
    assert inner.id in {r.id for r in deeper.reveal}
    revealed = _boxes(session.scene(view, reveal=[inner.id]).scene)
    assert revealed["inner"]["revealed"]
    elsewhere = session.create("element", {"name": "far", "parents": ["operator"]}, actor=PERSON)
    away = session.follow(view, [elsewhere.created[0].id])
    assert away.view is None and away.enter is None  # no common container, and no root yet
    session.enter(None, PERSON)
    assert session.follow(view, [elsewhere.created[0].id]).view is not None


def test_layout_on_request(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    session.place(view, {"quakelog.sync": (40, 40)}, actor=PERSON)
    session.layout(view, ["quakelog.sync"], PERSON)
    assert _stored(session, view)["E-4V92381F"][:2] != (39, 37)
    whole = session.layout(view, actor=PERSON)
    assert [r.id for r in whole.updated] == [view]


def test_the_cli(session: api.Session) -> None:
    def run(*args: str) -> str:
        result = CliRunner().invoke(
            main,
            ["-C", str(session.dir.parent), "--packs-dir", str(PACKS), *args],
            env={"NO_COLOR": "1"},
        )
        assert result.exit_code == 0, result.output
        return result.stdout

    assert run("view", "enter", "quakelog").startswith("created view V-")
    scene = json.loads(run("view", "show", "view:quakelog", "--mode", "focused"))
    assert scene["scene"]["mode"] == "focused"
    run("view", "place", "view:quakelog", "quakelog.sync", "20", "30")
    run("view", "add", "overview", "--element", "quakelog", "--element", "operator")
    assert "updated view" in run("view", "edit", "view:overview", "--expanded", "quakelog")
    run("view", "layout", "view:overview")
    run("element", "add", "parser", "--parent", "quakelog", "--view", "view:quakelog")
    run("view", "remove", "view:overview")
