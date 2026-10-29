"""The API's result schemas (ADR 0024 §4) against real results, and the shared fixtures of
scene differences (tests/fixtures/scene-differences/) that the web app's tests use too."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from conftest import REPO, copy_example

from pernocta import api
from pernocta.api import schemas
from pernocta.views.diff import apply, difference, full

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
FIXTURES = REPO / "tests" / "fixtures" / "scene-differences"


def _valid(name: str, value: Any) -> None:
    schema = {"$ref": f"#/$defs/{name}", "$defs": schemas.DEFS}
    jsonschema.validate(value, schema, cls=jsonschema.Draft202012Validator)


def test_the_schema_file_is_current() -> None:
    written = REPO / "docs" / "spec" / "schemas" / "api" / "v0" / schemas.FILE
    assert json.loads(written.read_text(encoding="utf-8")) == schemas.schema(), (
        "run: uv run python -m pernocta.api.schemas docs/spec/schemas/api/v0"
    )
    jsonschema.Draft202012Validator.check_schema(schemas.schema())


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    session.lock(PERSON)
    return session


def test_results_match_their_schemas(session: api.Session) -> None:
    _valid("ResolveResult", session.resolve("quakelog").to_json())
    _valid("RevisionResult", session.revision().to_json())
    entered = session.enter("quakelog", PERSON)
    _valid("EnterResult", entered.to_json())
    view = entered.view.id
    _valid("EnterResult", session.enter("quakelog", PERSON).to_json())  # opened: no write
    for mode in ("centered", "focused"):
        _valid("SceneResult", session.scene(view, mode).to_json())
    root = session.enter(None, PERSON).view.id
    old = session.scene(root).scene
    # A cluster with its shared child drawn, stored apart: fallbacks; then laid out:
    # regions.
    session.update(view, {"depth": 2}, actor=PERSON)
    a = session.create("element", {"name": "a", "parents": ["quakelog"]}, actor=PERSON)
    b = session.create("element", {"name": "b", "parents": ["quakelog"]}, actor=PERSON)
    written = session.create(
        "element", {"name": "both", "parents": [a.created[0].id, b.created[0].id]}, actor=PERSON
    )
    _valid("WriteResult", written.to_json())
    fallen = session.scene(view).scene
    assert fallen["fallbacks"]
    _valid("Scene", fallen)
    session.layout(view, actor=PERSON)
    clustered = session.scene(view).scene
    assert clustered["regions"]
    _valid("Scene", clustered)
    _valid("ChangesResult", session.changes(1).to_json())
    _valid("FollowResult", session.follow(root, [written.created[0].id]).to_json())
    change = difference(fallen, clustered)
    assert change is not None
    _valid("SceneDifference", change)
    _valid("SceneDifference", full(session.scene(root).scene))
    assert difference(old, session.scene(root).scene) is None  # it draws top-level boxes only
    with pytest.raises(api.UnknownReference) as raised:
        session.get("nowhere")
    _valid("ApiError", raised.value.to_json())


def _fixtures() -> list[Path]:
    return sorted(FIXTURES.glob("*.json"))


def test_there_are_fixtures() -> None:
    assert len(_fixtures()) >= 4, "run: uv run python tools/scene_fixtures.py"


@pytest.mark.parametrize("path", _fixtures(), ids=lambda p: p.stem)
def test_shared_fixtures(path: Path) -> None:
    """Each fixture is a scene before and after a change, and the difference between them;
    the web app's `applyDifference` must reproduce `new` from the other two as well."""
    fixture = json.loads(path.read_text(encoding="utf-8"))
    old, change, new = fixture["old"], fixture["difference"], fixture["new"]
    _valid("Scene", old)
    _valid("Scene", new)
    _valid("SceneDifference", change)
    assert difference(old, new) == change
    assert apply(old, change) == new
