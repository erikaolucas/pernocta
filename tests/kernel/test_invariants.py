"""Invariants (slice 1 step 4f; ADR 0015 §6, ADR 0018): paths in one kind's graph, graded.

A, M and B are elements in a row: A's `out` feeds M's `in`, M's `out` feeds B's `in`. M
lists what affects its output, exactly, or doesn't list it at all.
"""

from __future__ import annotations

import dataclasses
import re
import tempfile
from pathlib import Path

from pernocta import format_version
from pernocta.model import Connection, Element, Invariant, Kind, Model, NameSet, Port
from pernocta.project import ProjectResult, load_project
from pernocta.store import ModelStore
from tests.support import EXAMPLE, PREAMBLE, REPO

A, M, B, P = "E-AAAAAAAA", "E-MMMMMMMM", "E-BBBBBBBB", "E-PPPPPPPP"
A_OUT, M_IN, M_OUT, B_IN = "P-AAAAAAA1", "P-MMMMMMM1", "P-MMMMMMM2", "P-BBBBBBB1"
A_IN, B_OUT = "P-AAAAAAA2", "P-BBBBBBB2"
TRIGGER = NameSet.exactly("trigger")


def _row(m_lists: dict[str, frozenset[str]] | None = None, kinds: NameSet = TRIGGER) -> Model:
    elements = [Element(A, "a"), Element(M, "m"), Element(B, "b")]
    ports = [
        Port(A_OUT, A, "out", "produces"),
        Port(M_IN, M, "in", "consumes"),
        Port(M_OUT, M, "out", "produces", affected_by=m_lists or {}),
        Port(B_IN, B, "in", "consumes"),
    ]
    connections = [
        Connection("C-AAAAAAA1", A_OUT, M_IN, kinds=kinds),
        Connection("C-MMMMMMM1", M_OUT, B_IN, kinds=kinds),
    ]
    return Model(
        elements={e.id: e for e in elements},
        ports={p.id: p for p in ports},
        connections={c.id: c for c in connections},
    )


def _no_path(kind: str = "trigger", unless: frozenset[str] = frozenset()) -> Invariant:
    return Invariant(
        "I-AAAAAAA1",
        kind,
        "no_path",
        from_refs=frozenset({A}),
        to_refs=frozenset({B}),
        unless_through=unless,
    )


def _check(project: Path, model: Model, *invariants: Invariant) -> list[tuple[str, str, str]]:
    (project / "pernocta.toml").write_text(format_version.LINE, encoding="utf-8")
    model = dataclasses.replace(model, invariants={i.id: i for i in invariants})
    ModelStore(project).save(model)
    result: ProjectResult = load_project(project, Path(tempfile.mkdtemp()))
    return [(f.severity, str(f.location), f.message) for f in result.findings if f.code == "G10"]


def test_a_path_through_an_unlisted_element_is_possible(empty_project: Path) -> None:
    # M's output has no list: nothing is known, so every input may affect it.
    assert _check(empty_project, _row(), _no_path()) == [
        (
            "warning",
            "model/invariants.toml:6 [I-AAAAAAA1].from",
            "may be violated along kind 'trigger': a:out → m:in → m:out → b:in",
        )
    ]


def test_a_written_list_is_exact(empty_project: Path) -> None:
    # M's output is affected by exactly its input, so the path is definite (ADR 0018).
    listed = _row({"trigger": frozenset({M_IN})})
    assert _check(empty_project, listed, _no_path()) == [
        (
            "error",
            "model/invariants.toml:6 [I-AAAAAAA1].from",
            "is violated along kind 'trigger': a:out → m:in → m:out → b:in",
        )
    ]
    # Along a connection that is only possibly a trigger, it is only possible.
    perhaps = NameSet(frozenset({"data"}), frozenset({"data", "trigger"}))
    listed = _row({"trigger": frozenset({M_IN})}, kinds=perhaps)
    assert [s for s, _, _ in _check(empty_project, listed, _no_path())] == ["warning"]


def test_lists_rule_paths_out(empty_project: Path) -> None:
    unaffected = _row({"trigger": frozenset()})
    assert _check(empty_project, unaffected, _no_path()) == []
    # A list for a different kind leaves this kind's at its default: every input.
    other = _row({"data": frozenset()})
    assert len(_check(empty_project, other, _no_path())) == 1


def test_unless_through(empty_project: Path) -> None:
    assert _check(empty_project, _row(), _no_path(unless=frozenset({M}))) == []


def test_only_edges_of_the_kind_count(empty_project: Path) -> None:
    assert _check(empty_project, _row(kinds=NameSet.exactly("data")), _no_path()) == []
    # A connection that may be a trigger is a possible edge.
    perhaps = NameSet(frozenset(), frozenset({"data", "trigger"}))
    assert len(_check(empty_project, _row(kinds=perhaps), _no_path())) == 1


def test_a_direct_definite_connection_violates(empty_project: Path) -> None:
    model = _row()
    direct = Connection("C-AAAAAAA2", A_OUT, B_IN, kinds=NameSet.exactly("custom.fast"))
    fast = Kind("custom.fast", applies_to=frozenset({"connection"}), refines=frozenset({"trigger"}))
    model = dataclasses.replace(
        model,
        connections={**model.connections, direct.id: direct},
        kinds={fast.name: fast},
    )
    # A fast trigger is a trigger, so it is an edge of trigger's graph.
    assert _check(empty_project, model, _no_path()) == [
        (
            "error",
            "model/invariants.toml:6 [I-AAAAAAA1].from",
            "is violated along kind 'trigger': a:out → b:in",
        )
    ]


def test_elements_include_their_descendants(empty_project: Path) -> None:
    model = _row({"trigger": frozenset()})
    parent = Element(P, "p")
    model = dataclasses.replace(
        model,
        elements={
            **model.elements,
            P: parent,
            M: dataclasses.replace(model.elements[M], parent=P),
        },
    )
    # From the parent of M, which contains M's output: a path to b.
    invariant = dataclasses.replace(_no_path(), from_refs=frozenset({P}))
    assert len(_check(empty_project, model, invariant)) == 1


def test_no_cycle(empty_project: Path) -> None:
    model = _row()
    back = Connection("C-BBBBBBB1", B_OUT, "P-AAAAAAA2", kinds=TRIGGER)
    model = dataclasses.replace(
        model,
        ports={
            **model.ports,
            B_OUT: Port(B_OUT, B, "out", "produces"),
            A_IN: Port(A_IN, A, "in", "consumes"),
        },
        connections={**model.connections, back.id: back},
    )
    cycle = Invariant("I-AAAAAAA2", "trigger", "no_cycle", within=frozenset({A, M, B}))
    [(severity, where, message)] = _check(empty_project, model, cycle)
    assert (severity, where) == ("warning", "model/invariants.toml:6 [I-AAAAAAA2].within")
    assert message == (
        "may be violated along kind 'trigger': a:out → m:in → m:out → b:in → b:out → a:in → a:out"
    )
    # Written lists make the cycle definite.
    exact = dataclasses.replace(
        model,
        ports={
            **model.ports,
            M_OUT: Port(M_OUT, M, "out", "produces", affected_by={"trigger": frozenset({M_IN})}),
            B_OUT: Port(B_OUT, B, "out", "produces", affected_by={"trigger": frozenset({B_IN})}),
            "P-AAAAAAA1": Port(
                "P-AAAAAAA1", A, "out", "produces", affected_by={"trigger": frozenset({A_IN})}
            ),
        },
    )
    [(severity, _, message)] = _check(empty_project, exact, cycle)
    assert severity == "error"
    assert message.startswith("is violated along kind 'trigger': a:out → m:in")
    # Without the middle element, the loop is open.
    assert _check(empty_project, model, dataclasses.replace(cycle, within=frozenset({A, B}))) == []


def test_the_example_project_holds() -> None:
    # The database never causes the CLI to act: it has no output at all.
    result = load_project(EXAMPLE, Path(tempfile.mkdtemp()))
    assert [f for f in result.findings if f.code == "G10"] == []


def _example_f(project: Path, extra_connection: str = "") -> list[tuple[str, str, str]]:
    """structure-format's example F, R-E1FS: authoring and runtime joined only by the vault."""
    spec = (REPO / "docs" / "spec" / "structure-format.md").read_text(encoding="utf-8")
    [snippet] = [
        s for s in re.findall(r"```toml\n(.*?)```", spec, flags=re.DOTALL) if "E-F1ATH5KN" in s
    ]
    (project / "pernocta.toml").write_text(format_version.LINE, encoding="utf-8")
    parts = re.split(r"^# (model/\w+\.toml)\n", snippet, flags=re.MULTILINE)
    for name, body in zip(parts[1::2], parts[2::2], strict=True):
        text = body.rstrip("\n") + "\n"
        if name == "model/connections.toml":
            text += extra_connection
        (project / name).parent.mkdir(exist_ok=True)
        (project / name).write_text(PREAMBLE + "\n" + text, encoding="utf-8")
    result = load_project(project, Path(tempfile.mkdtemp()))
    return [
        (f.severity, f.location.record or "", f.message) for f in result.findings if f.code == "G10"
    ]


def test_example_f_holds(empty_project: Path) -> None:
    assert _example_f(empty_project) == []


def test_example_f_without_the_vault(empty_project: Path) -> None:
    # Authoring hands the runtime its packed assets directly: data reaches the runtime
    # without passing through the vault.
    bypass = (
        '\n[[connection]]\nid = "C-F9BYPA55"\nfrom = "P-F1PCK6RS"\nto = "P-F2AST9GH"\n'
        'kinds = { exact = ["data"] }\n'
    )
    assert _example_f(empty_project, bypass) == [
        (
            "error",
            "I-F3VXA2QD",
            "is violated along kind 'data': authoring:packed → runtime:assets",
        )
    ]


# ---- selection by element kind (ADR 0034 §3)

SLICE = Kind("custom.slice", applies_to=frozenset({"element"}))
FEATURE = Kind(
    "custom.feature", applies_to=frozenset({"element"}), refines=frozenset({"custom.slice"})
)
SLICES = frozenset({"kind:custom.slice"})


def _sliced(a: NameSet, b: NameSet) -> Model:
    row = _row()
    elements = {
        **row.elements,
        A: dataclasses.replace(row.elements[A], kinds=a),
        B: dataclasses.replace(row.elements[B], kinds=b),
    }
    return dataclasses.replace(
        row, elements=elements, kinds={SLICE.name: SLICE, FEATURE.name: FEATURE}
    )


def _independent(refs: frozenset[str] = SLICES) -> Invariant:
    return Invariant("I-AAAAAAA1", "trigger", "no_path", from_refs=refs, to_refs=refs)


def test_a_kind_selects_every_element_of_it(empty_project: Path) -> None:
    # A and B are slices, M isn't: the path from one slice to the other counts.
    model = _sliced(NameSet.exactly("custom.slice"), NameSet.exactly("custom.slice"))
    assert _check(empty_project, model, _independent()) == [
        (
            "warning",
            "model/invariants.toml:6 [I-AAAAAAA1].from",
            "may be violated along kind 'trigger': a:out → m:in → m:out → b:in",
        )
    ]


def test_a_kind_selects_the_kinds_refining_it(empty_project: Path) -> None:
    model = _sliced(NameSet.exactly("custom.feature"), NameSet.exactly("custom.slice"))
    assert len(_check(empty_project, model, _independent())) == 1


def test_a_kind_selects_only_what_definitely_has_it(empty_project: Path) -> None:
    # B may be a slice, or not: it isn't selected, so there is no second member.
    maybe = NameSet(must=frozenset(), may=frozenset({"custom.slice"}))
    model = _sliced(NameSet.exactly("custom.slice"), maybe)
    assert _check(empty_project, model, _independent()) == []


def test_a_path_back_to_the_same_member_doesnt_count(empty_project: Path) -> None:
    # A's input reaches A's output through A: a member reaching itself, not another.
    row = _row()
    model = dataclasses.replace(row, ports={**row.ports, A_IN: Port(A_IN, A, "in", "consumes")})
    assert _check(empty_project, model, _independent(frozenset({A}))) == []
    # Two members in both sets: the path between them still counts.
    assert len(_check(empty_project, model, _independent(frozenset({A, B})))) == 1


def test_an_unknown_kind_is_reported(empty_project: Path) -> None:
    (empty_project / "pernocta.toml").write_text(format_version.LINE, encoding="utf-8")
    invariant = _independent(frozenset({"kind:custom.nothing_like_it"}))
    ModelStore(empty_project).save(
        dataclasses.replace(_row(), invariants={invariant.id: invariant})
    )
    result = load_project(empty_project, Path(tempfile.mkdtemp()))
    assert [(f.code, str(f.location)) for f in result.findings if f.code == "D7"] == [
        ("D7", "model/invariants.toml:6 [I-AAAAAAA1].from"),
        ("D7", "model/invariants.toml:6 [I-AAAAAAA1].to"),
    ]
