"""Imports against the model's `requires` connections (ADR 0030 §4, §5): lifting, D2, D3
and D10, with the real Python pack."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import tree_sitter
import tree_sitter_python

from pernocta import api
from pernocta.code import grammars
from pernocta.code.lifting import lift
from pernocta.code.ownership import Ownership
from tests.support import locked
from tests.support.python import PACKS, configure
from tests.support.records import add, change

# domain → infra in rules.py, which web/views.py imports; infra imports only the standard
# library; util is imported by no one.
FILES = {
    "src/app/__init__.py": "",
    "src/app/domain/__init__.py": "",
    "src/app/domain/rules.py": "from app.infra import db\n\n\ndef check():\n    pass\n",
    "src/app/domain/types.py": "LIMIT = 1\n",
    "src/app/infra/__init__.py": "",
    "src/app/infra/db.py": "import sqlite3\n\nfrom app.domain import types\n",
    "src/app/web/__init__.py": "",
    "src/app/web/views.py": "from app.domain.rules import check\n",
    "src/app/util.py": "def first():\n    pass\n",
}


@pytest.fixture(autouse=True)
def python() -> Iterator[None]:
    previous = grammars.use(
        grammars.Preloaded({"python": tree_sitter.Language(tree_sitter_python.language())})
    )
    yield
    grammars.use(previous)


@pytest.fixture
def project(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    for path, text in FILES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, "utf-8")
    api.init(root)
    configure(root, 'include = ["src/**/*.py"]\nroots = ["src"]\n')
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def _element(
    session: api.Session, name: str, glob: str | None, parent: str | None = None, **more: object
) -> str:
    fields: dict[str, object] = {"name": name, "lifecycle_status": "implementation", **more}
    if glob is not None:
        fields["binds"] = [f"path:{glob}"]
    if parent is not None:
        fields["parent"] = parent
    element = add(session, "element", fields)
    for port, direction in (("requires", "produces"), ("provides", "consumes")):
        add(session, "port", {"element": element, "name": port, "direction": direction})
    return element


def _requires(session: api.Session, source: str, target: str, **more: object) -> str:
    fields: dict[str, object] = {
        "from": _port(session, source, "requires"),
        "to": _port(session, target, "provides"),
        "kinds": {"exact": ["requires"]},
        "type": {"exact": "nothing"},
        **more,
    }
    return add(session, "connection", fields)


def _port(session: api.Session, element: str, name: str) -> str:
    model = session.load().project.model
    return next(p for p in model.ports_of(element) if model.ports[p].name == name)


def _layers(session: api.Session) -> tuple[str, str, str]:
    return (
        _element(session, "domain", "src/app/domain/**"),
        _element(session, "infra", "src/app/infra/**"),
        _element(session, "web", "src/app/web/**"),
    )


def _found(session: api.Session, *codes: str) -> list[tuple[str, str, str]]:
    return [
        (f.code, str(f.severity), f.message) for f in session.load().findings if f.code in codes
    ]


def _no_path(session: api.Session, source: str, target: str, **more: object) -> str:
    fields: dict[str, object] = {
        "kind": "requires",
        "shape": "no_path",
        "from": [source],
        "to": [target],
        **more,
    }
    return add(session, "invariant", fields)


# ---- lifting


def test_imports_lift_to_the_elements_owning_the_code(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    result = project.load()
    assert result.code is not None
    ownership = _ownership(project)
    extracted = lift(result.code, ownership)
    assert set(extracted.edges()) == {(domain, infra), (infra, domain), (web, domain)}
    # Imports of the standard library aren't lifted; util.py has no owner.
    assert {i.found.specifier for i in extracted.imports} == {
        "app.infra",
        "app.domain",
        "app.domain.rules",
    }
    assert extracted.read == {domain, infra, web}


def _ownership(session: api.Session) -> Ownership:
    from pernocta.check.bindings import binding_findings

    result = session.load()
    assert result.code is not None
    return binding_findings(result.project, session.dir, result.code)[1]


# ---- D2


def test_an_undeclared_dependency_is_d2(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    assert _found(project, "D2") == [
        (
            "D2",
            "warning",
            "requires infra in the code (1 import, first `app.infra.db`), and no `requires` "
            "connection says so",
        ),
        (
            "D2",
            "warning",
            "requires domain in the code (1 import, first `app.domain.types`), and no "
            "`requires` connection says so",
        ),
        (
            "D2",
            "warning",
            "requires domain in the code (1 import, first `app.domain.rules:check`), and no "
            "`requires` connection says so",
        ),
    ]
    findings = [f for f in project.load().findings if f.code == "D2"]
    assert (findings[0].location.file, findings[0].location.line) == (
        Path("../src/app/domain/rules.py"),
        1,
    )
    assert findings[0].location.record == domain
    _requires(project, domain, infra)
    _requires(project, infra, domain)
    _requires(project, web, domain)
    assert _found(project, "D2", "D3") == []


def test_a_connection_between_ancestors_declares_it(project: api.Session) -> None:
    core = _element(project, "core", None)
    domain = _element(project, "domain", "src/app/domain/**", parent=core)
    infra = _element(project, "infra", "src/app/infra/**", parent=core)
    web = _element(project, "web", "src/app/web/**")
    _requires(project, domain, infra)
    _requires(project, infra, domain)
    _requires(project, web, core)
    assert _found(project, "D2") == []


def test_d2_is_info_for_a_possible_connection_or_an_early_element(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    _requires(project, domain, infra)
    _requires(project, web, domain)
    connection = _requires(project, infra, domain, kinds={"must": [], "may": ["requires", "data"]})
    assert _found(project, "D2") == [
        (
            "D2",
            "info",
            "requires domain in the code (1 import, first `app.domain.types`), and no "
            f"`requires` connection says so: {connection} only may be one",
        )
    ]
    change(project, connection, kinds={"exact": ["data"]})
    change(project, infra, lifecycle_status="design")
    assert [(c, s) for c, s, _ in _found(project, "D2")] == [("D2", "info")]


# ---- D3


def test_a_connection_with_no_import_behind_it_is_d3(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    _requires(project, domain, infra)
    _requires(project, infra, domain)
    _requires(project, web, domain)
    unsupported = _requires(project, web, infra)
    assert _found(project, "D3") == [
        (
            "D3",
            "warning",
            "no import behind it: no code web owns imports what infra owns. If the dependency "
            "is real but no import shows it, say `attrs.asserted = true`",
        )
    ]
    found = next(f for f in project.load().findings if f.code == "D3")
    assert found.location.record == unsupported
    change(project, unsupported, attrs={"asserted": True})
    assert _found(project, "D3") == []


def test_d3_needs_code_at_both_ends(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    elsewhere = _element(project, "service", None, attrs={"external": True})
    _requires(project, domain, infra)
    _requires(project, infra, domain)
    _requires(project, web, domain)
    _requires(project, web, elsewhere)
    _requires(project, elsewhere, domain)
    assert _found(project, "D3") == []


# ---- D10


def test_an_import_an_invariant_forbids_is_d10_and_not_d2(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    _requires(project, infra, domain)
    _requires(project, web, domain)
    invariant = _no_path(project, domain, infra)
    assert _found(project, "D2", "D10", "G10") == [
        (
            "D10",
            "error",
            "is violated in the code along kind 'requires': domain → infra "
            "(src/app/domain/rules.py imports `app.infra`)",
        )
    ]
    found = next(f for f in project.load().findings if f.code == "D10")
    assert found.location.record == invariant
    assert (found.location.file, found.location.line) == (Path("../src/app/domain/rules.py"), 1)


def test_imports_chaining_file_to_file_are_definite(project: api.Session) -> None:
    domain, infra, web = _layers(project)
    for source, target in ((domain, infra), (infra, domain), (web, domain)):
        _requires(project, source, target)
    # web/views.py imports domain/rules.py, which imports infra.
    _no_path(project, web, infra)
    assert _found(project, "D10") == [
        (
            "D10",
            "error",
            "is violated in the code along kind 'requires': web → domain → infra "
            "(src/app/web/views.py imports `app.domain.rules`, src/app/domain/rules.py "
            "imports `app.infra`)",
        )
    ]


def test_a_path_through_another_file_of_an_element_is_possible(project: api.Session) -> None:
    (project.dir.parent / "src/app/web/views.py").write_text("from app.domain import types\n")
    domain, infra, web = _layers(project)
    for source, target in ((domain, infra), (infra, domain), (web, domain)):
        _requires(project, source, target)
    invariant = _no_path(project, web, infra)
    # web reaches domain/types.py; domain reaches infra from rules.py.
    assert _found(project, "D10") == [
        (
            "D10",
            "warning",
            "may be violated in the code along kind 'requires': web → domain → infra "
            "(src/app/web/views.py imports `app.domain`, src/app/domain/rules.py imports "
            "`app.infra`), entering an element through one file and leaving through another",
        )
    ]
    change(project, invariant, unless_through=[domain])
    assert _found(project, "D10") == []


def test_a_cycle_between_elements_is_d10(project: api.Session) -> None:
    core = _element(project, "core", None)
    domain = _element(project, "domain", "src/app/domain/**", parent=core)
    infra = _element(project, "infra", "src/app/infra/**", parent=core)
    _requires(project, domain, infra)
    _requires(project, infra, domain)
    add(project, "invariant", {"kind": "requires", "shape": "no_cycle", "within": [core]})
    found = sorted(_found(project, "D10", "G10"))
    assert [(c, s) for c, s, _ in found] == [("D10", "warning"), ("G10", "warning")]
    # rules.py imports infra, whose db.py imports domain/types.py: two files of domain.
    assert found[0][2].startswith("may be violated in the code along kind 'requires': ")
    # Within one element, a cycle between its files isn't one.
    change(project, infra, binds=["path:src/app/infra/**", "path:src/app/domain/**"])
    change(project, domain, binds=[])
    assert _found(project, "D10") == []


def test_d10_is_info_while_an_element_is_early(project: api.Session) -> None:
    domain, infra, _ = _layers(project)
    change(project, infra, lifecycle_status="proposed")
    _no_path(project, domain, infra)
    assert [(c, s) for c, s, _ in _found(project, "D10")] == [("D10", "info")]


def test_an_invariant_over_another_kind_isnt_checked_on_the_code(project: api.Session) -> None:
    domain, infra, _ = _layers(project)
    _no_path(project, domain, infra, kind="trigger")
    assert _found(project, "D10") == []


# ---- measures (ADR 0034 §7)


def test_coupling_of_the_imports(project: api.Session) -> None:
    from pernocta.api import compare

    domain, infra, _ = _layers(project)
    result = project.load()
    measured = compare.extracted_of(result)
    assert measured is not None
    found = compare.coupling_json(measured, result, extracted=True)
    assert (found["elements"], found["edges"], found["undeclared"]) == (3, 3, 3)
    assert [[r["id"] for r in c] for c in found["cycles"]] == [sorted((domain, infra))]
    assert found["siblings"] == [{"parent": None, "edges": 3}]


def test_a_comparison_reports_the_imports_coupling(project: api.Session) -> None:
    from pernocta.api import compare
    from pernocta.api.states import state

    domain, infra, web = _layers(project)
    before = state(project.load())
    (project.dir.parent / "src/app/web/views.py").write_text("import app.infra.db\n")
    after = state(project.load())
    change = compare.compare(before, after).extracted
    assert [(e.source.id, e.target.id, e.connection) for e in change.edges_added] == [
        (web, infra, None)
    ]
    assert [(e.source.id, e.target.id) for e in change.edges_removed] == [(web, domain)]
    assert change.before is not None and change.after is not None
    assert (change.before["undeclared"], change.after["undeclared"]) == (3, 3)
