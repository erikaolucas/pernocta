"""`check --stats` (ADR 0031 §2): the model's size beside the code it binds, with the real
Python pack reading the code."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import api
from pernocta.operations.check import text as check_text
from pernocta.operations.check.work import check
from tests.support import PREAMBLE
from tests.support.python import element, python_project
from tests.support.records import add


@pytest.fixture
def project(tmp_path: Path) -> api.Session:
    return python_project(tmp_path / "repo")


def test_stats(project: api.Session) -> None:
    empty = check(project, stats=True).stats
    assert empty is not None
    assert (empty.total, empty.elements, empty.unmapped, empty.bound_lines) == (0, 0, 2, 0)
    assert empty.per_thousand is None
    assert check(project).stats is None

    app = element(project, "app")
    for name, binds in (
        ("store", ["python:app.store:Store"]),  # lines 14 to 26
        ("put", ["python:app.store:Store.put"]),  # inside Store: counted once
        ("util", ["path:src/app/util.py"]),  # 6 lines
        ("schema", ["path:data/*.sql"]),  # 1 line, a file no language pack reads
        ("later", []),
        ("gone", ["python:app.store:Gone"]),
    ):
        fields = {"name": name, "parent": app, "binds": binds, "lifecycle_status": "design"}
        add(project, "element", fields)
    add(project, "kind", {"name": "custom.system", "attrs": {"external": {"type": "any"}}})
    add(
        project,
        "element",
        {"name": "user", "kinds": {"exact": ["custom.system"]}, "attrs": {"external": True}},
    )
    add(project, "port", {"element": "app.util", "name": "out", "direction": "produces"})
    workers = project.dir / "templates" / "workers"
    workers.mkdir(parents=True)
    (workers / "elements.toml").write_text(
        f'{PREAMBLE}\n[[element]]\nid = "E-AAAAAAAA"\nname = "worker"\n', "utf-8"
    )

    found = check(project, ["app.util"], stats=True)
    assert found.findings == ()  # stats are the whole project's, whatever the scope
    stats = found.stats
    assert stats is not None
    assert dict(stats.records) == {"element": 8, "port": 1, "kind": 1, "template": 1}
    assert (stats.elements, stats.bound, stats.planned, stats.external) == (8, 4, 2, 1)
    assert stats.unmapped == 1
    assert stats.bound_lines == 13 + 6 + 1
    assert stats.per_thousand == 550.0  # 11 records for 20 lines
    assert found.to_json()["stats"]["per_thousand_lines"] == 550.0
    assert check_text.stats_lines(stats) == [
        "records: 11 (8 elements, 1 port, 1 kind, 1 template record)",
        "elements: 8, 4 bound, 2 planned, 1 external",
        "unmapped: 1 file",
        "bound code: 20 lines; 550.0 records per thousand lines",
    ]


def test_coupling_comes_with_the_stats(project: api.Session) -> None:
    requires = {"kinds": {"exact": ["requires"]}, "type": {"exact": "nothing"}}
    for name in ("a", "b"):
        add(project, "element", {"name": name})
        for port, direction in (("needs", "produces"), ("offers", "consumes")):
            add(
                project, "port", {"element": name, "name": port, "direction": direction, **requires}
            )
    add(project, "connection", {"from": "a:needs", "to": "b:offers", **requires})
    add(project, "connection", {"from": "b:needs", "to": "a:offers", **requires})
    found = check(project, stats=True)
    assert check(project).coupling is None
    assert found.coupling is not None
    assert (found.coupling["elements"], found.coupling["edges"]) == (2, 2)
    assert found.coupling["propagation_cost"] == 1.0
    [cycle] = found.coupling["cycles"]
    assert {member["path"] for member in cycle} == {"a", "b"}
    assert found.to_json()["coupling"] == found.coupling
    lines = check_text.coupling_lines(found.coupling)
    assert (
        lines[0]
        == "coupling: propagation cost 100.0% over 2 elements and 2 requires edges; 1 cycle"
    )
    assert lines[1] in ("  cycle: a, b", "  cycle: b, a")  # by ID
