"""types.md §6 end to end: files, packs, registry, engine and grades, in testkit's names.

B exports three symbols; A imports from B. At stage 1 the import is undecided but not
variables; at stage 2 it is exactly `x` and `z`. The import follows testkit's import
template (ADR 0017), whose connection's type bounds what may be imported. Records are
written by the store, the testkit pack is installed and locked, and every check goes
through the assembled registry.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from conftest import REPO

from pernocta.model import Connection, Element, Interval, Model, NameSet, Port, TemplateEntry
from pernocta.project import ProjectResult, load_project, lock_packs
from pernocta.sets.bounds import Bounds, Grade, bounds_from_interval, grade_flow
from pernocta.store import ModelStore
from pernocta.types import TypeEngine, TypeExpr, parse_type

A, B, ROOT = "E-AAAAAAAA", "E-BBBBBBBB", "E-CCCCCCCC"
COMPONENT = NameSet.exactly("testkit.component")
EXPORTS, IMPORTS, IMPORT = "P-BBBBBBBB", "P-AAAAAAAA", "C-AAAAAAAA"


def _image(of: str) -> frozenset[TemplateEntry]:
    """An image of testkit's import template, in the instance rooted at ROOT."""
    return frozenset({TemplateEntry(f"testkit:{of}", ROOT)})


EXPORTED = "(testkit.symbol:b:x | testkit.symbol:b:y | testkit.symbol:b:z)*"
STAGE_1 = Interval(may="(testkit.class | testkit.function)*", basis="open")
STAGE_2 = Interval.exactly("{testkit.symbol:b:x, testkit.symbol:b:z}")


def _model(provide: Interval) -> Model:
    return Model(
        elements={
            e.id: e
            for e in (
                Element(
                    ROOT, "a_imports_b", templates=frozenset({TemplateEntry("testkit:E-TKM00000")})
                ),
                Element(
                    A,
                    "a",
                    kinds=COMPONENT,
                    parents=frozenset({ROOT}),
                    templates=_image("E-TKM00002"),
                ),
                Element(
                    B,
                    "b",
                    kinds=COMPONENT,
                    parents=frozenset({ROOT}),
                    templates=_image("E-TKM00001"),
                ),
            )
        },
        ports={
            EXPORTS: Port(
                EXPORTS,
                B,
                "exports",
                "produces",
                kinds=NameSet.exactly("data"),
                type=Interval.exactly(EXPORTED),
                templates=_image("P-TKM00001"),
            ),
            # No type: ⊤, "I can receive anything".
            IMPORTS: Port(
                IMPORTS,
                A,
                "imports_b",
                "consumes",
                kinds=NameSet.exactly("data"),
                templates=_image("P-TKM00002"),
            ),
        },
        connections={
            IMPORT: Connection(
                IMPORT,
                EXPORTS,
                IMPORTS,
                kinds=NameSet.exactly("data"),
                phase="load",
                type=provide,
                templates=_image("C-TKM00001"),
            )
        },
    )


def _load(tmp_path: Path, empty_project: Path, provide: Interval) -> ProjectResult:
    packs = tmp_path / "packs"
    shutil.copytree(REPO / "tests" / "packs" / "testkit", packs / "testkit")
    (empty_project / "pernocta.toml").write_text(
        'format = 1\n\n[packs]\ntestkit = "*"\n', encoding="utf-8"
    )
    ModelStore(empty_project).save(_model(provide))
    lock_packs(empty_project, packs)
    return load_project(empty_project, packs)


class _Checks:
    def __init__(self, result: ProjectResult) -> None:
        self.model = result.project.model
        self.registry = result.registry
        self.engine = TypeEngine(result.registry)

    def bounds(self, interval: Interval) -> Bounds[TypeExpr]:
        return bounds_from_interval(interval, parse_type, self.engine)

    @property
    def carried(self) -> Bounds[TypeExpr]:
        return self.bounds(self.model.connections[IMPORT].type)

    def template_type(self) -> Bounds[TypeExpr]:
        """The type of the template connection the import is an image of."""
        [entry] = self.model.connections[IMPORT].templates
        found = self.registry.template(entry.of)
        assert found is not None and isinstance(found[1], Connection)
        return self.bounds(found[1].type)

    def port_type(self, port: str) -> Bounds[TypeExpr]:
        return self.bounds(self.model.ports[port].type)


def test_stage_2_is_safe_everywhere(tmp_path: Path, empty_project: Path) -> None:
    result = _load(tmp_path, empty_project, STAGE_2)
    # testkit's binding comes in a later slice (K11). A's port has no type, so it is only
    # possibly within the template's port (G6), and the flow into it only possibly
    # accepted (G9): nothing is known to be accepted (types.md T-11).
    assert [f.code for f in result.findings] == ["G9", "G6", "K11"]
    checks = _Checks(result)
    # Within the template: testkit.symbol knows x and z are functions.
    assert checks.engine.leq(checks.carried.may, checks.template_type().may).yes
    # Within what B exports: both are among its three symbols.
    exported = checks.port_type(EXPORTS)
    assert checks.engine.leq(checks.carried.may, exported.may).yes
    # Into A: its port's type is absent, the interval [⊥, ⊤]. Nothing is known to be
    # accepted, so the flow is only a possible mismatch (types.md T-11).
    accepted = checks.port_type(IMPORTS)
    assert checks.engine.leq(checks.carried.may, accepted.may).yes
    assert grade_flow(checks.engine, checks.carried, accepted).grade is Grade.POSSIBLE
    # Typed `any`, as types.md §6 now has it, A accepts anything: safe.
    anything = checks.bounds(Interval.exactly("any"))
    assert grade_flow(checks.engine, checks.carried, anything).grade is Grade.SAFE


def test_stage_1_is_open_but_rules_out_variables(tmp_path: Path, empty_project: Path) -> None:
    result = _load(tmp_path, empty_project, STAGE_1)
    checks = _Checks(result)
    assert checks.engine.leq(checks.carried.may, checks.template_type().may).yes
    # Not decided which symbols, so not yet known to be among B's: a possible mismatch.
    exported = checks.port_type(EXPORTS)
    assert grade_flow(checks.engine, checks.carried, exported).grade is Grade.POSSIBLE
    # Stage 2 refines stage 1; importing the variable y would not.
    engine = checks.engine
    assert engine.leq(parse_type(STAGE_2.exact or ""), checks.carried.may).yes
    assert engine.leq(parse_type("{testkit.symbol:b:y}"), checks.carried.may).no
