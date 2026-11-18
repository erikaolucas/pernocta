"""`pernocta status` (ADR 0034 §2): the working tree against HEAD, as text and JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema
import pytest

from pernocta import api
from pernocta.api.operations import definitions
from tests.support import commit_all
from tests.support.cli import run
from tests.support.python import PACKS, STORE, element, python_project
from tests.support.records import add, change

REQUIRES = {"kinds": {"exact": ["requires"]}, "type": {"exact": "nothing"}}


@pytest.fixture
def committed(tmp_path: Path) -> tuple[api.Session, str]:
    """A Python project with `store` and `util` bound, committed."""
    root = tmp_path / "repo"
    session = python_project(root)
    element(session, "store", "python:app.store:Store", status="proposed")
    element(session, "util", "path:src/app/util.py")
    for name in ("store", "util"):
        for port, direction in (("needs", "produces"), ("offers", "consumes")):
            fields = {"element": name, "name": port, "direction": direction, **REQUIRES}
            add(session, "port", fields)
    return session, commit_all(root, "first")


def _status(session: api.Session, *args: str) -> tuple[int, str]:
    result = run(session.dir.parent, "status", *args, packs=PACKS)
    return result.exit_code, result.stdout


def test_nothing_changed(committed: tuple[api.Session, str]) -> None:
    session, first = committed
    assert _status(session) == (0, f"against HEAD ({first[:12]})\nnothing changed\n")
    _, out = _status(session, "--format", "json")
    assert json.loads(out)["base"] == {"rev": "HEAD", "commit": first}


def test_what_changed(committed: tuple[api.Session, str]) -> None:
    session, first = committed
    root = session.dir.parent
    change(session, "store", lifecycle_status="implementation")
    add(session, "connection", {"from": "store:needs", "to": "util:offers", **REQUIRES})
    store = STORE.replace("        return item", "        return [item]")
    (root / "src" / "app" / "store.py").write_text(store, "utf-8")
    (root / "src" / "app" / "extra.py").write_text("def extra():\n    pass\n", "utf-8")
    code, out = _status(session)
    assert code == 0
    sections = out.split("\n\n")
    assert sections[0] == f"against HEAD ({first[:12]})"
    assert re.fullmatch(
        r"records:\n  added    connection C-\w{8}\n"
        r"  changed  element store \(E-\w{8}\): lifecycle_status",
        sections[1],
    )
    assert sections[2] == "lifecycle:\n  store: proposed → implementation"
    assert sections[3] == "code changed:\n  store: src/app/store.py"
    assert sections[4] == "unmapped:\n  src/app/extra.py"
    assert sections[5] == (
        "coupling:\n  propagation cost 50.0% → 75.0%\n  edges between siblings 0 → 1\n"
        "  + store requires util: 1 pair more"
    )
    assert sections[6].startswith("findings:\n  + src/app/extra.py:1: info D4 ")
    data = json.loads(_status(session, "--format", "json")[1])
    schema = {"$defs": dict(definitions()), "$ref": "#/$defs/StatusResult"}
    jsonschema.validate(data, schema)
    assert data["comparison"]["scope"]["unmapped"] == ["src/app/extra.py"]


def test_outside_a_repository(tmp_path: Path) -> None:
    session = python_project(tmp_path / "repo")
    result = run(session.dir.parent, "status", packs=PACKS)
    assert result.exit_code == 2 and "can't read the project at 'HEAD'" in result.output
