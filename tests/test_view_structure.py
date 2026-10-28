"""What a view draws and where, before geometry (ADR 0021 §2–§5)."""

from __future__ import annotations

from dataclasses import replace

from pernocta.model import Element, Model, Port, View
from pernocta.model.records import Connection
from pernocta.views.structure import End, structure


def _e(key: str, name: str, *parents: str) -> Element:
    return Element(id=key, name=name, parents=frozenset(parents))


def _p(key: str, element: str, name: str, direction: str) -> Port:
    return Port(id=key, element=element, name=name, direction=direction)  # type: ignore[arg-type]


#  system ─┬─ a ─┬─ a1, a2
#          │     └─ shared ── deep
#          └─ b ─┘
#  ext
ELEMENTS = [
    _e("E-SYSTEM00", "system"),
    _e("E-A0000000", "a", "E-SYSTEM00"),
    _e("E-B0000000", "b", "E-SYSTEM00"),
    _e("E-A1000000", "a1", "E-A0000000"),
    _e("E-A2000000", "a2", "E-A0000000"),
    _e("E-SHARED00", "shared", "E-A0000000", "E-B0000000"),
    _e("E-DEEP0000", "deep", "E-SHARED00"),
    _e("E-EXT00000", "ext"),
]
PORTS = [
    _p("P-AOUT0000", "E-A0000000", "out", "produces"),
    _p("P-BIN00000", "E-B0000000", "into", "consumes"),
    _p("P-A1OUT000", "E-A1000000", "out", "produces"),
    _p("P-A2OUT000", "E-A2000000", "out", "produces"),
    _p("P-A2IN0000", "E-A2000000", "into", "consumes"),
    _p("P-DOUT0000", "E-DEEP0000", "out", "produces"),
    _p("P-EXTIN000", "E-EXT00000", "into", "consumes"),
]
CONNECTIONS = [
    Connection(id="C-1", from_port="P-AOUT0000", to_port="P-BIN00000"),  # drawn ports
    Connection(id="C-2", from_port="P-DOUT0000", to_port="P-EXTIN000"),  # to outside
    Connection(id="C-3", from_port="P-A1OUT000", to_port="P-BIN00000"),  # bundled with C-4
    Connection(id="C-4", from_port="P-A2OUT000", to_port="P-BIN00000"),
    Connection(id="C-5", from_port="P-A1OUT000", to_port="P-A2IN0000"),  # inside a
]
MODEL = Model(
    elements={e.id: e for e in ELEMENTS},
    ports={p.id: p for p in PORTS},
    connections={c.id: c for c in CONNECTIONS},
)
SYSTEM = View(id="V-00000001", name="system", of="E-SYSTEM00", depth=1, primary=True)


def test_boxes_containers_and_overlaps() -> None:
    centered = structure(MODEL, SYSTEM)
    assert (centered.mode, centered.frame) == ("centered", "E-SYSTEM00")
    assert centered.drawn == {"E-A0000000", "E-B0000000"}
    assert centered.boxes == {"E-SYSTEM00", "E-A0000000", "E-B0000000"}
    assert centered.parents["E-A0000000"] == {"E-SYSTEM00"}
    assert centered.containers["E-A0000000"] == {"E-SYSTEM00"}
    # a and b share `shared`, which isn't drawn: they overlap all the same (C2).
    assert centered.overlaps == {frozenset({"E-A0000000", "E-B0000000"})}
    assert centered.clusters == (frozenset({"E-A0000000", "E-B0000000"}),)
    assert centered.collapsed == {"E-A0000000", "E-B0000000"}  # the frame's children are drawn

    focused = structure(MODEL, SYSTEM, "focused")
    assert focused.frame is None and focused.containers["E-A0000000"] == frozenset()

    deeper = structure(MODEL, replace(SYSTEM, depth=2))
    assert deeper.parents["E-SHARED00"] == {"E-A0000000", "E-B0000000"}
    # Shared by a and b, positioned in their common container.
    assert deeper.containers["E-SHARED00"] == {"E-SYSTEM00"}


def test_edges_bundles_and_stubs() -> None:
    edges = {e.connections: e for e in structure(MODEL, SYSTEM).edges}
    assert set(edges) == {("C-1",), ("C-2",), ("C-3", "C-4")}  # C-5 stays inside a
    direct = edges[("C-1",)]
    assert (direct.source.port, direct.target.port, direct.bundled) == (
        "P-AOUT0000",
        "P-BIN00000",
        False,
    )
    bundle = edges[("C-3", "C-4")]
    assert bundle.bundled and bundle.source == End(frozenset({"E-A0000000"}))
    stub = edges[("C-2",)]
    # From deep's place, where a and b overlap, to ext, outside the view.
    assert stub.source.place == {"E-A0000000", "E-B0000000"}
    assert stub.target == End(None, outside="E-EXT00000")
    assert stub.crosses_frame
    focused = {e.connections: e for e in structure(MODEL, SYSTEM, "focused").edges}
    assert not focused[("C-2",)].crosses_frame


def test_parents_the_view_doesnt_draw() -> None:
    curated = View(id="V-00000002", name="curated", elements=frozenset({"E-DEEP0000"}))
    found = structure(MODEL, curated)
    assert found.mode == "focused"  # a view of no element
    assert found.elsewhere == {"E-DEEP0000": ("E-SHARED00",)}
    assert found.containers["E-DEEP0000"] == frozenset()
    (edge,) = found.edges
    assert edge.target.outside == "E-EXT00000"
