"""What a view draws, and where, before any geometry (ADR 0021 §2–§5): boxes and their
nearest drawn ancestors, containers, the overlaps C2 requires and the clusters they
form, ports, and edges, bundled where an element is collapsed.

A **place** is a frozenset of drawn boxes: one drawn element's own box, or, for an
element the view doesn't draw, the boxes of its nearest drawn ancestors, whose
intersection it is.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from pernocta.model.model import Model
from pernocta.model.records import View
from pernocta.views import drawn

type Place = frozenset[str]
type Mode = Literal["centered", "focused"]


@dataclass(frozen=True, slots=True)
class End:
    """One end of an edge: anchored on a place (with its port, when the port's owner is
    drawn), or outside the view (naming the element there)."""

    place: Place | None
    port: str | None = None  # the port, when its owner is drawn; None for a bundle's end
    outside: str | None = None  # the element at this end, when it is outside the view

    @property
    def key(self) -> tuple[str, ...]:
        if self.place is None:
            return ("outside", self.outside or "")
        if self.port is not None:
            return ("port", self.port)
        return ("place", *sorted(self.place))


@dataclass(frozen=True, slots=True)
class Edge:
    connections: tuple[str, ...]  # one, or a bundle's (ADR 0021 §4), sorted
    source: End
    target: End
    crosses_frame: bool = False  # centered: crosses the frame on its way outside

    @property
    def bundled(self) -> bool:
        return len(self.connections) > 1 or (self.source.port is None or self.target.port is None)


@dataclass(frozen=True)
class Structure:
    view: View
    mode: Mode
    frame: str | None  # `of`, when the view is drawn centered
    drawn: frozenset[str]  # drawn elements, the frame not among them
    parents: Mapping[str, frozenset[str]]  # box → its nearest drawn ancestors
    containers: Mapping[str, frozenset[str]]  # box → its container (empty: the view)
    overlaps: frozenset[frozenset[str]]  # pairs of boxes that must overlap (C2)
    clusters: tuple[frozenset[str], ...]  # boxes joined by overlaps, two or more each
    collapsed: frozenset[str]  # boxes with children the view doesn't draw
    elsewhere: Mapping[str, tuple[str, ...]]  # box → its parents the view doesn't draw
    ports: Mapping[str, tuple[str, ...]] = field(
        default_factory=dict[str, tuple[str, ...]]
    )  # box → its own ports
    edges: tuple[Edge, ...] = ()

    @property
    def boxes(self) -> frozenset[str]:
        """Every box: the drawn elements, and the frame."""
        return self.drawn | (frozenset({self.frame}) if self.frame else frozenset[str]())


def structure(model: Model, view: View, mode: Mode | None = None) -> Structure:
    chosen: Mode = mode or ("centered" if view.of else "focused")
    if view.of is None or view.of not in model.elements:
        chosen = "focused"  # a view of no element can only be focused (ADR 0021 §3)
    return _Builder(model, view, chosen).build()


class _Builder:
    def __init__(self, model: Model, view: View, mode: Mode) -> None:
        self.model = model
        self.view = view
        self.mode: Mode = mode
        self.frame = view.of if mode == "centered" else None
        self.drawn = drawn(model, view)
        frame = frozenset({self.frame}) if self.frame else frozenset[str]()
        self.boxes: frozenset[str] = self.drawn | frame

    @cached_property
    def _descendants(self) -> Mapping[str, frozenset[str]]:
        return {b: frozenset(self.model.descendants(b)) for b in self.boxes}

    def _ancestors(self, element: str) -> frozenset[str]:
        return frozenset(self.model.ancestors(element))

    def nearest(self, element: str) -> frozenset[str]:
        """An element's nearest drawn ancestors: drawn ancestors with no drawn descendant
        that is also its ancestor (ADR 0021 §2)."""
        around = self._ancestors(element) & self.boxes
        return frozenset(
            a for a in around if not any(a in self._ancestors(b) for b in around if b != a)
        )

    def container(self, parents: frozenset[str]) -> frozenset[str]:
        """ADR 0021 §5: one nearest drawn ancestor is the container; for several, the
        innermost drawn elements containing them all; none, the view."""
        if len(parents) <= 1:
            return parents
        sets = [self._ancestors(p) & self.boxes for p in parents]
        common: frozenset[str] = sets[0].intersection(*sets[1:])
        return frozenset(
            c for c in common if not any(c in self._ancestors(d) for d in common if d != c)
        )

    def build(self) -> Structure:
        model = self.model
        boxes = sorted(self.boxes)
        parents = {b: self.nearest(b) for b in boxes}
        containers = {b: self.container(parents[b]) for b in boxes}
        overlaps: set[frozenset[str]] = set()
        for i, a in enumerate(boxes):
            for b in boxes[i + 1 :]:
                if a in self._ancestors(b) or b in self._ancestors(a):
                    continue
                if self._descendants[a] & self._descendants[b]:
                    overlaps.add(frozenset({a, b}))
        collapsed = frozenset(
            b for b in boxes if any(c not in self.boxes for c in model.children(b))
        )
        # Parents the view doesn't draw, for a badge (ADR 0021 §2); instance roots drawn as
        # outlines show as their outline instead, and the element the view is of is its
        # context, drawn or not (focused).
        elsewhere = {
            b: tuple(
                sorted(
                    p
                    for p in model.elements[b].parents
                    if p not in self.boxes
                    and p != self.view.of
                    and p not in self.view.instances
                    and p not in model.transient
                )
            )
            for b in boxes
        }
        return Structure(
            view=self.view,
            mode=self.mode,
            frame=self.frame,
            drawn=self.drawn,
            parents=parents,
            containers=containers,
            overlaps=frozenset(overlaps),
            clusters=_components(overlaps),
            collapsed=collapsed,
            elsewhere={b: p for b, p in elsewhere.items() if p},
            ports={b: model.ports_of(b) for b in boxes if model.ports_of(b)},
            edges=self._edges(),
        )

    # ---- edges (ADR 0021 §4)

    def _end(self, port_id: str, other_owner: str) -> End | Literal["inside"]:
        owner = self.model.ports[port_id].element
        if owner in self.boxes:
            return End(frozenset({owner}), port=port_id)
        places = self.nearest(owner)
        if not places:
            return End(None, outside=owner)
        around_other = {other_owner, *self._ancestors(other_owner)}
        if all(a in around_other for a in places):
            return "inside"  # the connection stays inside every place it could leave
        return End(places)

    def _edges(self) -> tuple[Edge, ...]:
        model = self.model
        groups: defaultdict[tuple[tuple[str, ...], ...], list[str]] = defaultdict(list)
        ends: dict[tuple[tuple[str, ...], ...], tuple[End, End]] = {}
        for connection in sorted(model.connections.values(), key=lambda c: c.id):
            source_port = model.ports.get(connection.from_port)
            target_port = model.ports.get(connection.to_port)
            if source_port is None or target_port is None:
                continue
            source = self._end(source_port.id, target_port.element)
            target = self._end(target_port.id, source_port.element)
            if source == "inside" or target == "inside":
                continue
            if source.place is None and target.place is None:
                continue
            key: tuple[tuple[str, ...], ...] = (source.key, target.key)
            if source.port is not None and target.port is not None:
                key = (*key, (connection.id,))  # ports of drawn elements: never bundled
            groups[key].append(connection.id)
            ends[key] = (source, target)
        edges: list[Edge] = []
        for key in sorted(groups):
            source, target = ends[key]
            edges.append(
                Edge(
                    tuple(sorted(groups[key])),
                    source,
                    target,
                    crosses_frame=self._crosses(source, target),
                )
            )
        return tuple(edges)

    def _crosses(self, source: End, target: End) -> bool:
        """Centered: one end inside the frame, the other outside it."""
        if self.frame is None:
            return False
        inside = self._descendants[self.frame]

        def within(end: End) -> bool:
            return end.place is not None and all(p in inside for p in end.place)

        return within(source) != within(target)


def _components(pairs: set[frozenset[str]]) -> tuple[frozenset[str], ...]:
    """The connected groups of boxes the overlap pairs join, sorted."""
    neighbours: defaultdict[str, set[str]] = defaultdict(set)
    for pair in pairs:
        a, b = sorted(pair)
        neighbours[a].add(b)
        neighbours[b].add(a)
    seen: set[str] = set()
    found: list[frozenset[str]] = []
    for start in sorted(neighbours):
        if start in seen:
            continue
        group: set[str] = set()
        stack = [start]
        while stack:
            node = stack.pop()
            if node in group:
                continue
            group.add(node)
            stack.extend(neighbours[node] - group)
        seen |= group
        found.append(frozenset(group))
    return tuple(sorted(found, key=lambda g: sorted(g)))
