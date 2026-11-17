"""Two states of a project compared (ADR 0029 §2): records with their fields, lifecycle,
findings, coupling, scope, bindings, requirement coverage and invariants; and a state
without the project."""

from __future__ import annotations

from pathlib import Path

import jsonschema
import pytest

from pernocta import api
from pernocta.api.compare import FieldChange, compare
from pernocta.api.operations import definitions
from pernocta.api.states import State, Unit
from pernocta.requirements import new_file_text
from tests.support import commit_all
from tests.support.python import STORE, element, python_project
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
def states(tmp_path: Path) -> tuple[api.Session, State, State]:
    """`a` requires `b`, which an invariant forbids; then `a` is implemented and described,
    its missing code unbound, and satisfies the first requirement; `c` is added, `b` requires
    `a`, the first requirement is retitled and the second rewritten, with a section."""
    api.init(tmp_path)
    session = api.open_project(tmp_path)
    a = _element(session, "a", lifecycle_status="proposed", binds=["path:missing/*.py"])
    _element(session, "b")
    _requires(session, "a", "b")
    add(session, "invariant", {"kind": "requires", "shape": "no_path", "from": ["a"], "to": ["b"]})
    _requirement(session, "R-0000000A", "First")
    _requirement(session, "R-0000000B", "Second", "Some text.\n\n")
    base = session.state()
    change(session, a, lifecycle_status="implementation", description="Does a.", binds=[])
    change(session, a, satisfies=["R-0000000A"])
    _element(session, "c")
    _requires(session, "b", "a")
    _requirement(session, "R-0000000A", "First, renamed")
    _requirement(session, "R-0000000B", "Second", "## Scope\n\nOther text.\n\n")
    return session, base, session.state()


def test_records_and_their_fields(states: tuple[api.Session, State, State]) -> None:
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
        FieldChange("satisfies", None, ["R-0000000A"]),
        FieldChange("description", None, "Does a."),
        FieldChange("binds", ["path:missing/*.py"], None),
    )
    assert changed["R-0000000A"].fields == (FieldChange("title", "First", "First, renamed"),)
    assert not changed["R-0000000A"].body
    assert changed["R-0000000B"].fields == () and changed["R-0000000B"].body
    # The other way round, what was added is removed.
    backwards = compare(head, base)
    assert backwards.records.removed == compared.records.added


def test_lifecycle_and_findings(states: tuple[api.Session, State, State]) -> None:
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
    states: tuple[api.Session, State, State],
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
    states: tuple[api.Session, State, State],
) -> None:
    _, _, head = states
    compared = compare(State(None), head)
    assert head.project is not None
    model = head.project.project.model
    assert len(compared.records.added) == (
        len(model.elements) + len(model.ports) + len(model.connections) + 1 + 2
    )
    assert compared.findings_added == head.project.findings
    assert compared.coupling.before is None
    assert len(compared.coupling.edges_added) == 2
    assert compare(head, State(None)).records.removed == compared.records.added
    assert compare(State(None), State(None)).json()["coupling"]["after"] is None


def test_the_json_has_its_schema(states: tuple[api.Session, State, State]) -> None:
    _, base, head = states
    schema = {"$defs": dict(definitions()), "$ref": "#/$defs/Comparison"}
    for compared in (compare(base, head), compare(State(None), head), compare(head, State(None))):
        jsonschema.validate(compared.json(), schema)
    as_json = compare(base, head).json()
    assert as_json["records"]["changed"][0]["fields"][0] == {
        "field": "lifecycle_status",
        "before": "proposed",
        "after": "implementation",
    }
    assert "body" not in as_json["records"]["changed"][0]
    assert as_json["records"]["changed"][-1]["body"] is True


def test_requirement_coverage(states: tuple[api.Session, State, State]) -> None:
    _, base, head = states
    coverage = {c.ref.id: c for c in compare(base, head).requirements}
    assert set(coverage) == {"R-0000000A", "R-0000000B"}
    [satisfier] = coverage["R-0000000A"].satisfied_by_added
    assert (satisfier.ref.path, satisfier.section) == ("a", None)
    assert coverage["R-0000000B"].sections_added == ("scope",)
    assert compare(head, base).requirements[0].satisfied_by_removed == (satisfier,)


def test_invariants(states: tuple[api.Session, State, State]) -> None:
    _, base, head = states
    [change] = compare(base, head).invariants
    assert (change.kind, change.before, change.after) == ("requires", "violated", "violated")
    [edge] = change.edges_added
    assert edge.record_type == "connection" and change.edges_removed == ()
    assert compare(State(None), head).invariants[0].before is None


def _python(root: Path) -> api.Session:
    session = python_project(root)
    element(session, "store", "python:app.store:Store")
    element(session, "gone", "python:app.store:Gone")
    element(session, "util", "path:src/app/util.py")
    return session


def test_scope_and_bindings(tmp_path: Path) -> None:
    """Changing a definition puts its element in scope; code a binding names appearing
    changes the binding; a new file nothing binds is unmapped."""
    session = _python(tmp_path / "repo")
    base = session.state()
    code = session.dir.parent / "src" / "app"
    store = STORE.replace("        return item", "        return [item]")
    (code / "store.py").write_text(store + "\n\nclass Gone:\n    pass\n", "utf-8")
    (code / "extra.py").write_text("def extra():\n    pass\n", "utf-8")
    compared = compare(base, session.state())
    scope = {c.ref.path: c.files for c in compared.scope.elements}
    assert scope == {"store": ("src/app/store.py",), "gone": ("src/app/store.py",)}
    assert compared.scope.unmapped == ("src/app/extra.py",)
    [binding] = compared.bindings
    assert (binding.ref.path, binding.binding) == ("gone", "python:app.store:Gone")
    assert (binding.before, binding.after) == ("no", "yes")
    assert binding.added == (Unit("src/app/store.py", "app.store:Gone"),)


def test_scope_leaves_out_code_outside_bound_definitions(tmp_path: Path) -> None:
    session = _python(tmp_path / "repo")
    base = session.state()
    store = session.dir.parent / "src" / "app" / "store.py"
    store.write_text(STORE.replace("LIMIT = 10", "LIMIT = 20"), "utf-8")
    compared = compare(base, session.state())
    assert compared.scope.elements == () and compared.scope.unmapped == ()  # the file is bound


def test_a_revision_against_the_working_tree(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    session = _python(root)
    commit_all(root, "first")
    util = root / "src" / "app" / "util.py"
    util.write_text(util.read_text("utf-8") + "\n\ndef third():\n    pass\n", "utf-8")
    compared = compare(session.state("HEAD"), session.state())
    assert [(c.ref.path, c.files) for c in compared.scope.elements] == [
        ("util", ("src/app/util.py",))
    ]
    assert compared.records.added == compared.records.changed == ()
