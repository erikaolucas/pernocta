"""Coupling along `requires` (ADR 0034 §7): propagation cost, cycles and edges between
siblings, over declared connections and over lifted imports."""

from __future__ import annotations

from pathlib import Path

from pernocta import api
from pernocta.metrics import Edge, coupling, extracted_coupling, reachable
from tests.support.records import add

REQUIRES = {"kinds": {"exact": ["requires"]}, "type": {"exact": "nothing"}}


def _element(session: api.Session, name: str, **fields: object) -> str:
    key = add(session, "element", {"name": name, **fields})
    for port, direction in (("needs", "produces"), ("offers", "consumes")):
        add(session, "port", {"element": key, "name": port, "direction": direction, **REQUIRES})
    return key


def _requires(session: api.Session, source: str, target: str, **kinds: object) -> str:
    fields = {**REQUIRES, **kinds}
    return add(
        session, "connection", {"from": f"{source}:needs", "to": f"{target}:offers", **fields}
    )


def test_propagation_cost_and_cycles(tmp_path: Path) -> None:
    api.init(tmp_path)
    session = api.open_project(tmp_path)
    a, b, c = (_element(session, n) for n in ("a", "b", "c"))
    _element(session, "outside", attrs={"external": True})
    ab = _requires(session, "a", "b")
    bc = _requires(session, "b", "c")
    cb = _requires(session, "c", "b")
    _requires(session, "a", "outside")  # not the system's
    _requires(session, "c", "a", kinds={"may": ["data", "requires"]})  # only possibly
    project = session.load()
    measured = coupling(project.project.model, project.registry.kind_domain("connection"))
    assert measured.elements == tuple(sorted((a, b, c)))
    assert measured.edges == tuple(sorted((Edge(a, b, ab), Edge(b, c, bc), Edge(c, b, cb))))
    assert measured.reachable == 3 + 2 + 2  # a reaches all three; b and c reach each other
    assert measured.propagation_cost == round(7 / 9, 4)
    assert measured.cycles == (tuple(sorted((b, c))),)


def test_reachability_counts_each_element_reaching_itself() -> None:
    assert reachable(["x", "y"], []) == {("x", "x"), ("y", "y")}
    chain = [Edge("x", "y", "C-1"), Edge("y", "z", "C-2")]
    assert len(reachable(["x", "y", "z"], chain)) == 3 + 2 + 1


def test_a_model_without_elements(tmp_path: Path) -> None:
    api.init(tmp_path)
    project = api.open_project(tmp_path).load()
    measured = coupling(project.project.model, project.registry.kind_domain("connection"))
    assert (measured.elements, measured.reachable, measured.cycles) == ((), 0, ())
    assert measured.propagation_cost is None


def test_edges_between_siblings(tmp_path: Path) -> None:
    api.init(tmp_path)
    session = api.open_project(tmp_path)
    layer = _element(session, "layer")
    one = _element(session, "one", parent=layer)
    two = _element(session, "two", parent=layer)
    other = _element(session, "other")
    sideways = _requires(session, "layer.one", "layer.two")
    _requires(session, "layer.two", "other")  # a child and a top-level element: not siblings
    top = _requires(session, "layer", "other")
    project = session.load()
    measured = coupling(project.project.model, project.registry.kind_domain("connection"))
    assert set(measured.siblings) == {Edge(one, two, sideways), Edge(layer, other, top)}


def test_coupling_of_lifted_imports(tmp_path: Path) -> None:
    api.init(tmp_path)
    session = api.open_project(tmp_path)
    a, b, c = (_element(session, n) for n in ("a", "b", "c"))
    outside = _element(session, "outside", attrs={"external": True})
    model = session.load().project.model
    measured = extracted_coupling(model, [(a, b), (b, a), (b, c), (c, outside), (a, a)])
    assert measured.edges == tuple(sorted((Edge(a, b), Edge(b, a), Edge(b, c))))
    assert measured.cycles == (tuple(sorted((a, b))),)
    assert measured.reachable == 3 + 3 + 1
    assert len(measured.siblings) == 3
