"""`new_requirement` (api.md §4.8) and `pernocta req new`: a new requirement file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from pernocta import api
from pernocta.cli import main
from pernocta.operations.new_requirement.work import new_requirement
from tests.support import PERSON


@pytest.fixture
def fresh(tmp_path: Path) -> api.Session:
    api.init(tmp_path)
    return api.open_project(tmp_path)


def _codes(session: api.Session) -> list[str]:
    return [f.code for f in session.load().findings]


def test_new_requirement(fresh: api.Session) -> None:
    parent = new_requirement(fresh, "Fetch a time window: of events", "functional", actor=PERSON)
    assert parent.file == f"requirements/{parent.id}-fetch-a-time-window-of-events.md"
    text = (fresh.dir / parent.file).read_text(encoding="utf-8")
    assert text.startswith(
        f"---\nformat: 0.18.0\nid: {parent.id}\n"
        "title: 'Fetch a time window: of events'\nkind: functional\n---\n"
    )
    child = new_requirement(fresh, "At most a day", "constraint", parent.id.lower(), PERSON)
    assert fresh.get(child.id).record["parent"] == parent.id
    assert [c["id"] for c in fresh.get(parent.id).neighbourhood["children"]] == [child.id]
    assert _codes(fresh) == ["D6", "D6"]  # nothing else: the files are current
    with pytest.raises(api.UsageError):
        new_requirement(fresh, "t", "wish")
    with pytest.raises(api.UsageError):
        new_requirement(fresh, "two\nlines", "functional")
    with pytest.raises(api.UnknownReference):
        new_requirement(fresh, "t", "functional", "R-0000000Z")


def test_req_new(tmp_path: Path) -> None:
    def run(*args: str) -> str:
        result = CliRunner().invoke(main, ["-C", str(tmp_path), *args], env={"NO_COLOR": "1"})
        assert result.exit_code == 0, result.output
        return result.stdout

    api.init(tmp_path)
    shown = run("req", "new", "Fetch a window", "--kind", "functional").strip()
    assert shown.startswith("pernocta/requirements/R-") and shown.endswith("-fetch-a-window.md")
    key = Path(shown).name[:10]
    created = json.loads(
        run("req", "new", "A day", "--kind", "constraint", "--parent", key, "--format", "json")
    )
    assert created["api"] == "0.1.0"
    assert f"parent: {key}" in (tmp_path / "pernocta" / created["file"]).read_text("utf-8")
    children = api.open_project(tmp_path).get(key).neighbourhood["children"]
    assert [c["id"] for c in children] == [created["id"]]
