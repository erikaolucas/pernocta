"""Derived structure (record-format §3.9): exposure, boundaries, composed relations."""

from __future__ import annotations

import dataclasses

from conftest import EXAMPLE

from pernocta.model import UNMODELLED, Connection, Direction, Element, Model, NameSet, Port
from pernocta.model.model import Relation
from pernocta.store import ModelStore

# Elements: top T contains A and B; A contains leaf a1, B contains leaf b1; X is a
# separate top-level tree.
T, A, B, A1, B1, X = (
    "E-TTTTTTTT",
    "E-AAAAAAAA",
    "E-BBBBBBBB",
    "E-A1A1A1A1",
    "E-B1B1B1B1",
    "E-XXXXXXXX",
)
A1_IN, A1_OUT, A1_FREE = "P-A1A1A1A1", "P-A1A1A1A2", "P-A1A1A1A3"
B1_IN, B1_OUT = "P-B1B1B1B1", "P-B1B1B1B2"
X_OUT, X_IN = "P-XXXXXXX1", "P-XXXXXXX2"


def _port(
    id: str, element: str, direction: Direction, affected_by: frozenset[str] | None = None
) -> Port:
    lists = {} if affected_by is None else {"data": affected_by}
    return Port(id, element, id[2:].lower(), direction, affected_by=lists)


def _connect(*pairs: tuple[str, str]) -> dict[str, Connection]:
    return {
        f"C-{index:08d}": Connection(f"C-{index:08d}", source, target)
        for index, (source, target) in enumerate(pairs)
    }


def _model(**parents: str | None) -> Model:
    """The nested model; `parents` overrides elements' parents, for regrouping."""
    hierarchy: dict[str, str | None] = {T: None, A: T, B: T, A1: A, B1: B, X: None}
    hierarchy.update(parents)
    ports = [
        _port(A1_IN, A1, "consumes"),
        _port(A1_OUT, A1, "produces", frozenset({A1_IN})),
        _port(A1_FREE, A1, "produces"),
        _port(B1_IN, B1, "consumes"),
        _port(B1_OUT, B1, "produces"),  # absent: every input, plus unmodelled
        _port(X_OUT, X, "produces"),
        _port(X_IN, X, "consumes"),
    ]
    return Model(
        elements={
            e: Element(e, e[2:].lower(), parents=frozenset({p} if p else ()))
            for e, p in hierarchy.items()
        },
        ports={p.id: p for p in ports},
        connections=_connect((X_OUT, A1_IN), (A1_OUT, B1_IN), (B1_OUT, X_IN)),
    )


def test_descendants_and_ancestors() -> None:
    model = _model()
    assert model.descendants(T) == (A1, A, B1, B)  # sorted by ID
    assert model.descendants(A1) == ()
    assert model.ancestors(A1) == (A, T)  # nearest first
    assert model.ancestors(X) == ()


def test_exposure_in_a_tree_follows_the_lowest_common_ancestor() -> None:
    model = _model()
    assert model.exposed_by(A1_IN) == (A, T)  # connected from another tree
    assert model.exposed_by(A1_OUT) == (A,)  # meets b1_in at T: exposed strictly below
    assert model.exposed_by(B1_IN) == (B,)
    assert model.exposed_by(B1_OUT) == (B, T)
    assert model.exposed_by(A1_FREE) == ()  # unconnected: exposed by no parent
    assert model.exposed_by(X_OUT) == ()  # top-level: no ancestors
    assert model.boundary(T) == (A1_IN, B1_OUT)
    assert model.boundary(A) == (A1_IN, A1_OUT)
    assert model.boundary(A1) == (A1_IN, A1_OUT, A1_FREE)  # a leaf's own ports, all of them


def test_leaf_relations_come_from_the_lists() -> None:
    model = _model()
    assert model.affects(A1, "data") == {A1_OUT: {A1_IN}, A1_FREE: {A1_IN, UNMODELLED}}
    assert model.affects(B1, "data") == {B1_OUT: {B1_IN, UNMODELLED}}
    assert model.affects(X, "data") == {X_OUT: {X_IN, UNMODELLED}}


def test_parent_relations_are_composed_along_internal_connections() -> None:
    model = _model()
    assert model.affects(A, "data") == {A1_OUT: {A1_IN}}
    assert model.affects(B, "data") == {B1_OUT: {B1_IN, UNMODELLED}}
    # b1_out ← b1_in ← a1_out ← a1_in, and b1_out's absent list adds unmodelled.
    assert model.affects(T, "data") == {B1_OUT: {A1_IN, UNMODELLED}}


def test_regrouping_changes_exposure_but_not_the_outer_relation() -> None:
    G = "E-GGGGGGGG"
    model = _model(**{B: G})
    model = dataclasses.replace(
        model, elements={**model.elements, G: Element(G, "group", parents=frozenset({T}))}
    )
    assert model.exposed_by(B1_IN) == (B, G)
    assert model.exposed_by(B1_OUT) == (B, G, T)
    assert model.boundary(G) == (B1_IN, B1_OUT)
    assert model.affects(G, "data") == {B1_OUT: {B1_IN, UNMODELLED}}
    assert model.affects(T, "data") == _model().affects(T, "data")


def test_unlisted_ports_owned_by_a_parent_are_conservative() -> None:
    P, C, Y = "E-PPPPPPPP", "E-CCCCCCCC", "E-YYYYYYYY"
    P_IN, P_OUT, C_OUT, Y_IN = "P-PPPPPPP1", "P-PPPPPPP2", "P-CCCCCCC1", "P-YYYYYYY1"
    model = Model(
        elements={
            P: Element(P, "parent"),
            C: Element(C, "child", parents=frozenset({P})),
            Y: Element(Y, "outside"),
        },
        ports={
            p.id: p
            for p in [
                _port(P_IN, P, "consumes"),  # undelegated, unconnected: still exposed
                _port(P_OUT, P, "produces"),
                _port(C_OUT, C, "produces", frozenset()),  # constant
                _port(Y_IN, Y, "consumes"),
            ]
        },
        connections=_connect((C_OUT, Y_IN)),
    )
    assert model.boundary(P) == (C_OUT, P_IN, P_OUT)
    # p_out has no list: every input and unmodelled. p_in may affect every output, so
    # even the constant c_out is, seen from outside the parent, possibly affected by it.
    assert model.affects(P, "data") == {C_OUT: {P_IN}, P_OUT: {P_IN, UNMODELLED}}
    assert model.affects(C, "data") == {C_OUT: frozenset()}


def test_a_partly_delegated_parent_uses_its_own_lists() -> None:
    # Top-down, half done: c1 → c2 are filled in; p_in and p_out still belong to the parent.
    P, C1, C2, Y = "E-PPPPPPPP", "E-C1C1C1C1", "E-C2C2C2C2", "E-YYYYYYYY"
    P_IN, P_OUT = "P-PPPPPPP1", "P-PPPPPPP2"
    C_IN, C_MID, D_IN, D_OUT = "P-C1C1C1C1", "P-C1C1C1C2", "P-C2C2C2C1", "P-C2C2C2C2"
    Y_OUT, Y_IN = "P-YYYYYYY1", "P-YYYYYYY2"
    model = Model(
        elements={
            P: Element(P, "parent"),
            C1: Element(C1, "first", parents=frozenset({P})),
            C2: Element(C2, "second", parents=frozenset({P})),
            Y: Element(Y, "outside"),
        },
        ports={
            p.id: p
            for p in [
                _port(P_IN, P, "consumes"),
                # Names a child's internal input by ID: p_out follows d_in, not p_in.
                _port(P_OUT, P, "produces", frozenset({D_IN})),
                _port(C_IN, C1, "consumes"),
                _port(C_MID, C1, "produces", frozenset({C_IN})),
                _port(D_IN, C2, "consumes"),
                _port(D_OUT, C2, "produces", frozenset({D_IN})),
                _port(Y_OUT, Y, "produces"),
                _port(Y_IN, Y, "consumes"),
            ]
        },
        connections=_connect((Y_OUT, C_IN), (C_MID, D_IN), (D_OUT, Y_IN)),
    )
    assert model.boundary(P) == (C_IN, D_OUT, P_IN, P_OUT)
    # d_out comes from the children; the undelegated p_in may still reach it.
    assert model.affects(P, "data") == {D_OUT: {C_IN, P_IN}, P_OUT: {C_IN}}


def test_cycles_and_dangling_references_do_not_break_derivation() -> None:
    model = Model(
        elements={
            "E-AAAAAAAA": Element("E-AAAAAAAA", "a", parents=frozenset({"E-BBBBBBBB"})),
            "E-BBBBBBBB": Element("E-BBBBBBBB", "b", parents=frozenset({"E-AAAAAAAA"})),
        },
        ports={"P-AAAAAAAA": _port("P-AAAAAAAA", "E-AAAAAAAA", "produces")},
        connections=_connect(("P-AAAAAAAA", "P-MISSING0")),
    )
    assert model.descendants("E-AAAAAAAA") == ("E-BBBBBBBB",)
    assert model.exposed_by("P-AAAAAAAA") == ()
    assert model.affects("E-AAAAAAAA", "data") == {"P-AAAAAAAA": {UNMODELLED}}


def test_example_system_relation() -> None:
    model = ModelStore(EXAMPLE).load().model
    quakelog = "E-8JRH24SB"
    assert model.boundary(quakelog) == ("P-1NZVXZE8", "P-7FN4CQSA", "P-DN10B1JQ", "P-VJ1KW5V5")
    # The operator's commands enter quakelog, and the call instance cli_sync, which hold the
    # cli but not the operator.
    assert model.exposed_by("P-1NZVXZE8") == ("E-3MCS7Q1A", quakelog)
    assert model.exposed_by("P-19JQ1FRH") == ()  # cli → sync stays inside both
    # The query to USGS depends only on CLI commands: cli → sync → fetcher, no unmodelled.
    assert model.affects(quakelog, "data") == {"P-VJ1KW5V5": {"P-1NZVXZE8"}}


def test_each_kind_has_its_own_relation() -> None:
    # One element: `out` follows `a` along triggers, `b` along data; nothing for waits.
    E, A, B, OUT = "E-AAAAAAAA", "P-AAAAAAA1", "P-AAAAAAA2", "P-AAAAAAA3"
    ports = [
        Port(A, E, "a", "consumes"),
        Port(B, E, "b", "consumes"),
        Port(
            OUT,
            E,
            "out",
            "produces",
            affected_by={
                "trigger": frozenset({A}),
                "data": frozenset({B, UNMODELLED}),
                "testkit.wait": frozenset(),
            },
        ),
    ]
    model = Model(elements={E: Element(E, "e")}, ports={p.id: p for p in ports})
    assert model.affects(E, "trigger") == {OUT: {A}}
    assert model.affects(E, "data") == {OUT: {B, UNMODELLED}}
    assert model.affects(E, "testkit.wait") == {OUT: frozenset()}
    assert model.affects(E, "other.kind") == {OUT: {A, B, UNMODELLED}}  # no list: everything


def test_overlapping_parents() -> None:
    # ADR 0017's example: A, B and C in W, each pair wrapped by an instance (X, Y, Z).
    W, A, B, C, X, Y, Z = (f"E-{c}0000000" for c in "WABCXYZ")
    parents = {A: {W, X, Z}, B: {W, X, Y}, C: {W, Y, Z}, X: {W}, Y: {W}, Z: {W}}
    names = {W: "w", A: "a", B: "b", C: "c", X: "a_b", Y: "b_c", Z: "c_a"}
    ports = [
        _port("P-A0000AB0", A, "produces"),
        _port("P-B0000AB0", B, "consumes"),
        _port("P-B0000BC0", B, "produces"),
        _port("P-C0000BC0", C, "consumes"),
    ]
    model = Model(
        elements={e: Element(e, names[e], parents=frozenset(parents.get(e, ()))) for e in names},
        ports={p.id: p for p in ports},
        connections=_connect(("P-A0000AB0", "P-B0000AB0"), ("P-B0000BC0", "P-C0000BC0")),
    )
    assert model.children(X) == (A, B)
    assert model.ancestors(A) == (W, X, Z)
    # a → b is inside X, so X shows nothing of it; Z contains a but not b, so exposes a's port.
    assert model.exposed_by("P-A0000AB0") == (Z,)
    assert model.exposed_by("P-B0000AB0") == (Y,)
    assert model.exposed_by("P-B0000BC0") == (X,)
    assert model.boundary(X) == ("P-B0000BC0",)
    # Several paths: the shortest is shown, and among equals the earliest IDs from the top.
    assert model.path(A) == "w.a"
    assert model.path(X) == "w.a_b"
    deep = "E-D0000000"
    model = dataclasses.replace(
        model,
        elements={
            **{
                e: dataclasses.replace(el, parents=el.parents - {W})
                for e, el in model.elements.items()
                if e in (A, B, C)
            },
            **{e: el for e, el in model.elements.items() if e not in (A, B, C)},
            deep: Element(deep, "d", parents=frozenset({Y, Z})),
        },
    )
    assert model.path(A) == "w.a_b.a"  # through X (E-X…) before Z (E-Z…)
    assert model.path(deep) == "w.b_c.d"  # through Y before Z


def test_written_lists_are_definite() -> None:
    # ADR 0018: a written list is exact, an absent one says nothing. a1 lists its input,
    # b1 doesn't; the connections between them name no kinds, so they are only possible.
    model = _model()
    assert model.affects_bounds(A1, "data")[A1_OUT] == Relation(
        frozenset({A1_IN}), frozenset({A1_IN})
    )
    assert model.affects_bounds(B1, "data")[B1_OUT] == Relation(
        frozenset(), frozenset({B1_IN, UNMODELLED})
    )
    assert model.affects_bounds(A, "data")[A1_OUT].definite == {A1_IN}
    # Through t: a1's written list, then a possible connection: possible only.
    assert model.affects_bounds(T, "data")[B1_OUT].definite == frozenset()
    # Make the connection a definite data edge and b1's list written: t's relation is definite.
    data = dataclasses.replace(model.connections["C-00000001"], kinds=NameSet.exactly("data"))
    b1_out = dataclasses.replace(model.ports[B1_OUT], affected_by={"data": frozenset({B1_IN})})
    model = dataclasses.replace(
        model,
        connections={**model.connections, data.id: data},
        ports={**model.ports, B1_OUT: b1_out},
    )
    assert model.affects_bounds(T, "data")[B1_OUT] == Relation(
        frozenset({A1_IN}), frozenset({A1_IN})
    )
