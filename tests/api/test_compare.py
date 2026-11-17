"""Two states of a project compared (ADR 0029 §2): records with their fields, lifecycle,
findings and coupling; and a state without the project."""

from __future__ import annotations

from pathlib import Path

import jsonschema
import pytest

from pernocta import api
from pernocta.api.compare import FieldChange, compare
from pernocta.api.operations import definitions
from pernocta.project import ProjectResult
from pernocta.requirements import new_file_text
from tests.support.records import add, change

REQUIRES = {"kinds": {"exact": ["requires"]}, "type": {"exact": "nothing"}}


def _element(session: api.Session, name: str, **fields: object) -> str:
    key = add(session, "element", {"name": name, **fields})
    for port, direction in (("needs", "produces"), ("offers", "consumes")):
        add(session, "port", {"element": name, "name": port, "direction": direction, **REQUIRES})
    return key


def _requires(session: api.Session, source: str, target: str) -> str:
    return add(
        session, "connection", {"from": f"{source}:needs", "to": f"{target}:offers", **REQUIRES}
    )


def _requirement(session: api.Session, key: str, title: str, body: str = "") -> None:
    text = new_file_text(key, title, "functional", None)
    (session.dir / "requirements").mkdir(exist_ok=True)
    path = session.dir / "requirements" / f"{key}-r.md"
    path.write_text(text.replace("---\n\n", f"---\n\n{body}", 1), "utf-8")


@pytest.fixture
def states(tmp_path: Path) -> tuple[api.Session, ProjectResult, ProjectResult]:
    """`a` requires `b`; then `a` is implemented and described, its missing code unbound,
    `c` is added, `b` requires `a`, one requirement is retitled and another rewritten."""
    api.init(tmp_path)
    session = api.open_project(tmp_path)
    a = _element(session, "a", lifecycle_status="proposed", binds=["path:missing/*.py"])
    _element(session, "b")
    _requires(session, "a", "b")
    _requirement(session, "R-0000000A", "First")
    _requirement(session, "R-0000000B", "Second", "Some text.\n\n")
    base = session.load()
    change(session, a, lifecycle_status="implementation", description="Does a.", binds=[])
    _element(session, "c")
    _requires(session, "b", "a")
    _requirement(session, "R-0000000A", "First, renamed")
    _requirement(session, "R-0000000B", "Second", "Other text.\n\n")
    return session, base, session.load()


def test_records_and_their_fields(states: tuple[api.Session, ProjectResult, ProjectResult]) -> None:
    _, base, head = states
    compared = compare(base, head)
    added = [(r.record_type, r.path) for r in compared.records.added]
    assert ("element", "c") in added and ("port", "c:needs") in added
    assert [r.record_type for r in compared.records.added].count("connection") == 1
    assert compared.records.removed == ()
    changed = {c.ref.path or c.ref.id: c for c in compared.records.changed}
    assert set(changed) == {"a", "R-0000000A", "R-0000000B"}
    assert changed["a"].fields == (
        FieldChange("lifecycle_status", "proposed", "implementation"),
        FieldChange("description", None, "Does a."),
        FieldChange("binds", ["path:missing/*.py"], None),
    )
    assert changed["R-0000000A"].fields == (FieldChange("title", "First", "First, renamed"),)
    assert not changed["R-0000000A"].body
    assert changed["R-0000000B"].fields == () and changed["R-0000000B"].body
    # The other way round, what was added is removed.
    backwards = compare(head, base)
    assert backwards.records.removed == compared.records.added


def test_lifecycle_and_findings(states: tuple[api.Session, ProjectResult, ProjectResult]) -> None:
    _, base, head = states
    compared = compare(base, head)
    [lifecycle] = compared.lifecycle
    assert (lifecycle.ref.path, lifecycle.before, lifecycle.after) == (
        "a",
        "proposed",
        "implementation",
    )
    resolved = [(f.code, f.location.record) for f in compared.findings_resolved]
    assert ("D1", compared.lifecycle[0].ref.id) in resolved  # the missing code is unbound
    assert compare(base, base).findings_added == compare(base, base).findings_resolved == ()


def test_coupling_and_the_edges_that_moved_it(
    states: tuple[api.Session, ProjectResult, ProjectResult],
) -> None:
    _, base, head = states
    coupling = compare(base, head).coupling
    assert coupling.before is not None and coupling.after is not None
    assert (coupling.before["elements"], coupling.before["reachable_pairs"]) == (2, 3)
    assert (coupling.after["elements"], coupling.after["reachable_pairs"]) == (3, 5)
    assert coupling.after["propagation_cost"] == round(5 / 9, 4)
    [edge] = coupling.edges_added
    assert (edge.source.path, edge.target.path, edge.pairs) == ("b", "a", 1)
    assert coupling.edges_removed == ()
    assert [{r.path for r in c} for c in coupling.cycles_formed] == [{"a", "b"}]  # by ID
    assert compare(head, base).coupling.cycles_broken == coupling.cycles_formed


def test_a_state_without_the_project(
    states: tuple[api.Session, ProjectResult, ProjectResult],
) -> None:
    _, _, head = states
    compared = compare(None, head)
    model = head.project.model
    assert len(compared.records.added) == (
        len(model.elements) + len(model.ports) + len(model.connections) + 2
    )
    assert compared.findings_added == head.findings
    assert compared.coupling.before is None
    assert len(compared.coupling.edges_added) == 2
    assert compare(head, None).records.removed == compared.records.added
    assert compare(None, None).json()["coupling"]["after"] is None


def test_the_json_has_its_schema(states: tuple[api.Session, ProjectResult, ProjectResult]) -> None:
    _, base, head = states
    schema = {"$defs": dict(definitions()), "$ref": "#/$defs/Comparison"}
    for compared in (compare(base, head), compare(None, head), compare(head, None)):
        jsonschema.validate(compared.json(), schema)
    as_json = compare(base, head).json()
    assert as_json["records"]["changed"][0]["fields"][0] == {
        "field": "lifecycle_status",
        "before": "proposed",
        "after": "implementation",
    }
    assert "body" not in as_json["records"]["changed"][0]
    assert as_json["records"]["changed"][-1]["body"] is True
