"""Coupling along `requires` (ADR 0034 §7): propagation cost, cycles, and edges between
siblings, over two graphs.

The graphs' nodes are the system's elements: every element of the model except those
standing for something outside it (`attrs.external`). Their edges:

- **declared** (`coupling`): the connections whose kinds definitely include `requires`, or
  a kind refining it, from the element owning the `from` port to the element owning the
  `to` port. Possible edges, connections that only may be `requires`, aren't counted;
- **extracted** (`extracted_coupling`): the lifted edges (`pernocta.code.lifting`), from
  the element owning the importing code to the element owning what it imports.

An edge to or from an external element, or within one element, isn't counted.

- **Propagation cost** is the share of ordered pairs (*a*, *b*) where *a* reaches *b*, each
  element reaching itself (MacCormack, Rusnak and Baldwin 2006): the expected share of the
  system a change to one element can affect.
- **Cycles** are strongly connected components of more than one element.
- **Siblings** are the edges between two children of one parent, or two top-level
  elements: in a layer, ADR 0034 §3's rule 1 says there are none. Which parents are layers
  is the project's own word (a kind), so every parent's are counted.

Which elements count, parents beside their children or not, is still open (ADR 0034 §7).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from pernocta.model.model import Model
from pernocta.sets.logic import Answer
from pernocta.sets.names import NameSets
from pernocta.vocabulary import REQUIRES

EXTERNAL = "external"


@dataclass(frozen=True, order=True)
class Edge:
    """A `requires` edge between elements: a declared connection, or lifted imports."""

    source: str  # element IDs
    target: str
    connection: str | None = None  # None: lifted from imports


@dataclass(frozen=True)
class Coupling:
    elements: tuple[str, ...]  # the graph's nodes, sorted
    edges: tuple[Edge, ...]  # sorted
    reachable: int  # ordered pairs (a, b) where a reaches b, each element reaching itself
    cycles: tuple[tuple[str, ...], ...]  # each sorted; sorted
    siblings: tuple[Edge, ...]  # the edges between children of one parent; sorted

    @property
    def propagation_cost(self) -> float | None:
        """`reachable` over the number of ordered pairs, to four places; None without
        elements."""
        if not self.elements:
            return None
        return round(self.reachable / len(self.elements) ** 2, 4)


def coupling(model: Model, kinds: NameSets) -> Coupling:
    """The declared coupling of `model`, whose connection kinds are `kinds` (the
    registry's)."""
    edges: set[Edge] = set()
    for connection in model.connections.values():
        if kinds.has(kinds.close(connection.kinds.must), REQUIRES) is not Answer.YES:
            continue
        source_port = model.ports.get(connection.from_port)
        target_port = model.ports.get(connection.to_port)
        if source_port is None or target_port is None:
            continue
        edges.add(Edge(source_port.element, target_port.element, connection.id))
    return _measure(model, edges)


def extracted_coupling(model: Model, lifted: Iterable[tuple[str, str]]) -> Coupling:
    """The coupling of the code: `lifted` are the lifted edges, as (source, target)."""
    return _measure(model, {Edge(source, target) for source, target in lifted})


def _measure(model: Model, edges: Iterable[Edge]) -> Coupling:
    elements = tuple(
        sorted(e.id for e in model.elements.values() if e.attrs.get(EXTERNAL) is not True)
    )
    nodes = set(elements)
    counted = tuple(
        sorted(e for e in edges if e.source != e.target and e.source in nodes and e.target in nodes)
    )
    siblings = tuple(
        e for e in counted if model.elements[e.source].parent == model.elements[e.target].parent
    )
    return Coupling(
        elements,
        counted,
        len(reachable(elements, counted)),
        _cycles(elements, counted),
        siblings,
    )


def reachable(elements: Iterable[str], edges: Iterable[Edge]) -> frozenset[tuple[str, str]]:
    """Every ordered pair (a, b) where a reaches b along `edges`, each element reaching
    itself."""
    following = _following(edges)
    pairs: set[tuple[str, str]] = set()
    for start in elements:
        seen = {start}
        pending = [start]
        while pending:
            for target in following.get(pending.pop(), ()):
                if target not in seen:
                    seen.add(target)
                    pending.append(target)
        pairs.update((start, end) for end in seen)
    return frozenset(pairs)


def _following(edges: Iterable[Edge]) -> Mapping[str, list[str]]:
    following: dict[str, list[str]] = {}
    for edge in edges:
        following.setdefault(edge.source, []).append(edge.target)
    return following


def _cycles(elements: tuple[str, ...], edges: tuple[Edge, ...]) -> tuple[tuple[str, ...], ...]:
    """Strongly connected components of more than one element (Tarjan's algorithm, without
    recursion)."""
    following = _following(edges)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    found: list[tuple[str, ...]] = []
    for root in elements:
        if root in index:
            continue
        work = [(root, iter(following.get(root, ())))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        while work:
            node, targets = work[-1]
            target = next(targets, None)
            if target is not None:
                if target not in index:
                    index[target] = low[target] = len(index)
                    stack.append(target)
                    on_stack.add(target)
                    work.append((target, iter(following.get(target, ()))))
                elif target in on_stack:
                    low[node] = min(low[node], index[target])
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    found.append(tuple(sorted(component)))
    return tuple(sorted(found))
