"""An immutable snapshot of the whole structure model, with navigation indexes.

Besides navigation, the snapshot derives what is never stored (record-format §3.9): which
elements expose each port, and each element's input-to-output relation.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from pernocta.model.records import (
    Connection,
    Element,
    Instance,
    Invariant,
    Kind,
    Port,
    TypeDef,
    View,
)
from pernocta.vocabulary import UNMODELLED

type Step = Literal["definite", "possible"]


@dataclass(frozen=True, slots=True)
class Relation:
    """What affects an output: definitely, and possibly (`definite` ⊆ `possible`)."""

    definite: frozenset[str]
    possible: frozenset[str]


@dataclass(frozen=True)
class Model:
    """All records, keyed by ID or name.

    Files store only each element's `parent`; the children index is derived here so that
    both directions can be navigated. Containment is meant to be a tree (ADR 0026 §1), and
    every walk here stops at cycles and missing parents.

    In a template context, `template_of` says which template each record belongs to
    (ADR 0026 §2).
    """

    elements: Mapping[str, Element] = field(default_factory=dict[str, Element])
    ports: Mapping[str, Port] = field(default_factory=dict[str, Port])
    connections: Mapping[str, Connection] = field(default_factory=dict[str, Connection])
    views: Mapping[str, View] = field(default_factory=dict[str, View])
    kinds: Mapping[str, Kind] = field(default_factory=dict[str, Kind])
    types: Mapping[str, TypeDef] = field(default_factory=dict[str, TypeDef])
    invariants: Mapping[str, Invariant] = field(default_factory=dict[str, Invariant])
    instances: Mapping[str, Instance] = field(default_factory=dict[str, Instance])
    # Template contexts only: record ID → the template it belongs to (ADR 0026 §2), as
    # loaded from the directories. A new record's comes from its top-level element
    # (`template_name`), so only new top-level elements and instances are added here.
    template_of: Mapping[str, str] = field(default_factory=dict[str, str])

    # ---- containment

    @cached_property
    def _children(self) -> Mapping[str | None, tuple[str, ...]]:
        children: defaultdict[str | None, list[str]] = defaultdict(list)
        for element in self.elements.values():
            children[element.parent].append(element.id)
        return {parent: tuple(sorted(ids)) for parent, ids in children.items()}

    def children(self, element_id: str | None) -> tuple[str, ...]:
        """Direct children of an element, or the top-level elements for None. Sorted by ID."""
        return self._children.get(element_id, ())

    def _parents(self, element_id: str) -> list[str]:
        element = self.elements.get(element_id)
        if element is None or element.parent is None or element.parent not in self.elements:
            return []
        return [element.parent]

    def ancestors(self, element_id: str) -> tuple[str, ...]:
        """Every element containing this one, nearest first, then by ID. Excludes the element
        itself, even in a cycle, and parents that don't exist."""
        seen = {element_id}
        found: list[str] = []
        layer = [element_id]
        while layer:
            layer = sorted({p for e in layer for p in self._parents(e) if p not in seen})
            seen.update(layer)
            found.extend(layer)
        return tuple(found)

    def in_cycle(self, element_id: str) -> bool:
        """Whether this element contains itself, through one or more `parent` steps."""
        return self.cycle(element_id) is not None

    def cycle(self, element_id: str) -> tuple[str, ...] | None:
        """The `parent` cycle through this element, starting and ending with it, or None."""
        routes: dict[str, tuple[str, ...]] = {element_id: (element_id,)}
        layer = [element_id]
        while layer:
            following: dict[str, tuple[str, ...]] = {}
            for current in layer:
                for parent in sorted(self._parents(current)):
                    route = (*routes[current], parent)
                    if parent == element_id:
                        return route
                    if parent not in routes and parent not in following:
                        following[parent] = route
            routes.update(following)
            layer = sorted(following)
        return None

    @cached_property
    def _paths(self) -> Mapping[str, tuple[str, ...]]:
        """Each reachable element's path of IDs from the top."""
        best: dict[str, tuple[str, ...]] = {}
        layer = {e: (e,) for e in self.children(None)}
        while layer:
            best.update(layer)
            following: dict[str, tuple[str, ...]] = {}
            for element_id, route in layer.items():
                for child in self.children(element_id):
                    candidate = (*route, child)
                    if child not in best and (
                        child not in following or candidate < following[child]
                    ):
                        following[child] = candidate
            layer = following
        return best

    def path(self, element_id: str) -> str | None:
        """Dotted name path, e.g. `quakelog.event_store`. In a template context, the
        template's name comes first: `call.caller` (ADR 0026 §2).

        None if the element is missing, or no chain of existing parents reaches the top.
        """
        route = self._paths.get(element_id)
        if route is None:
            return None
        names = [self.elements[e].name for e in route]
        template = self.template_of.get(route[0])
        return ".".join([template, *names] if template is not None else names)

    def top(self, element_id: str) -> str | None:
        """The top-level element containing this one (itself at the top level), or None
        when no chain of existing parents reaches the top."""
        route = self._paths.get(element_id)
        return None if route is None else route[0]

    def template_name(self, record: Element | Port | Connection | Invariant) -> str | None:
        """In a template context, the template a record belongs to (ADR 0026 §2): its
        top-level element's. A port goes with its element, a connection with the element of
        its `from` port, and an invariant with the earliest element or port it names."""
        match record:
            case Element():
                owner: str | None = record.id
            case Port():
                owner = record.element
            case Connection():
                port = self.ports.get(record.from_port)
                owner = None if port is None else port.element
            case Invariant():
                refs = record.from_refs | record.to_refs | record.within | record.unless_through
                owners = sorted(
                    r if r in self.elements else self.ports[r].element
                    for r in refs
                    if r in self.elements or r in self.ports
                )
                owner = owners[0] if owners else None
        top = None if owner is None else self.top(owner)
        if top is not None and top in self.template_of:
            return self.template_of[top]
        return self.template_of.get(record.id)

    def templates(self) -> tuple[str, ...]:
        """In a template context, the templates it holds, sorted."""
        return tuple(sorted(set(self.template_of.values())))

    # ---- ports and connections

    @cached_property
    def _ports_by_element(self) -> Mapping[str, tuple[str, ...]]:
        ports: defaultdict[str, list[str]] = defaultdict(list)
        for port in self.ports.values():
            ports[port.element].append(port.id)
        return {element: tuple(sorted(ids)) for element, ids in ports.items()}

    def ports_of(self, element_id: str) -> tuple[str, ...]:
        return self._ports_by_element.get(element_id, ())

    @cached_property
    def _connections_by_port(self) -> Mapping[str, tuple[str, ...]]:
        connections: defaultdict[str, list[str]] = defaultdict(list)
        for connection in self.connections.values():
            connections[connection.from_port].append(connection.id)
            if connection.to_port != connection.from_port:
                connections[connection.to_port].append(connection.id)
        return {port: tuple(sorted(ids)) for port, ids in connections.items()}

    def connections_of(self, port_id: str) -> tuple[str, ...]:
        return self._connections_by_port.get(port_id, ())

    def port_path(self, port_id: str) -> str | None:
        """`quakelog.event_store:upsert`, or None if the element's path is unknown."""
        port = self.ports.get(port_id)
        if port is None:
            return None
        element_path = self.path(port.element)
        return None if element_path is None else f"{element_path}:{port.name}"

    # ---- derived structure (record-format §3.9)

    def descendants(self, element_id: str) -> tuple[str, ...]:
        """Children, grandchildren, …, sorted by ID. Excludes the element itself."""
        found: set[str] = set()
        pending = list(self.children(element_id))
        while pending:
            child = pending.pop()
            if child not in found and child != element_id:
                found.add(child)
                pending.extend(self.children(child))
        return tuple(sorted(found))

    @cached_property
    def _exposure(self) -> Mapping[str, frozenset[str]]:
        """Port → the elements other than its owner that expose it."""
        exposing: defaultdict[str, set[str]] = defaultdict(set)
        for connection in self.connections.values():
            source = self.ports.get(connection.from_port)
            target = self.ports.get(connection.to_port)
            if source is None or target is None:
                continue
            for port, other in ((source, target), (target, source)):
                around_other = {other.element, *self.ancestors(other.element)}
                for ancestor in self.ancestors(port.element):
                    if ancestor not in around_other:
                        exposing[port.id].add(ancestor)
        return {port: frozenset(elements) for port, elements in exposing.items()}

    def exposed_by(self, port_id: str) -> tuple[str, ...]:
        """The elements that expose a port, nearest its owner first.

        A connection exposes the port at each end in the owner's ancestors strictly below
        the two ends' lowest common ancestor (ADR 0013 §4). Unconnected ports, and
        connections inside an element, expose nothing.
        """
        port = self.ports.get(port_id)
        exposing = self._exposure.get(port_id, frozenset())
        if port is None or not exposing:
            return ()
        return tuple(a for a in self.ancestors(port.element) if a in exposing)

    @cached_property
    def _boundaries(self) -> Mapping[str, tuple[str, ...]]:
        boundary: defaultdict[str, set[str]] = defaultdict(set)
        for port in self.ports.values():
            boundary[port.element].add(port.id)
        for port_id, elements in self._exposure.items():
            for element in elements:
                boundary[element].add(port_id)
        return {element: tuple(sorted(ports)) for element, ports in boundary.items()}

    def boundary(self, element_id: str) -> tuple[str, ...]:
        """The ports on an element's boundary, sorted by ID: those it owns and those it exposes."""
        return self._boundaries.get(element_id, ())

    @cached_property
    def _relations(self) -> dict[tuple[str, str], Mapping[str, Relation]]:
        return {}

    def affects(
        self,
        element_id: str,
        kind: str,
        is_edge: Callable[[Connection], bool] | None = None,
    ) -> Mapping[str, frozenset[str]]:
        """Each producing port on the boundary → what on the boundary may affect it along
        connection kind `kind`: the possible part of `affects_bounds`.

        `is_edge` decides which connections may be edges; by default, those whose kinds may
        name `kind` literally.
        """
        if is_edge is None:
            relations = self.affects_bounds(element_id, kind)
        else:
            test = is_edge

            def possibly(connection: Connection) -> Step | None:
                return "possible" if test(connection) else None

            relations = self.affects_bounds(element_id, kind, possibly)
        return {output: relation.possible for output, relation in relations.items()}

    def affects_bounds(
        self,
        element_id: str,
        kind: str,
        edge: Callable[[Connection], Step | None] | None = None,
    ) -> Mapping[str, Relation]:
        """Each producing port on the boundary → what on the boundary affects it along
        connection kind `kind` (ADR 0015 §5, ADR 0018): definitely, and possibly.

        Values are consuming ports on the boundary, and UNMODELLED. For a leaf they are its
        `affected_by.<kind>` lists: a written list is exact, so its entries are definite; an
        absent list says nothing, so every input and UNMODELLED are possible. For a parent
        they are composed from its descendants' lists along the connections inside it that
        are edges of the kind's graph: definite along definite edges and written entries,
        possible otherwise. A port owned by a parent may have a list too, naming consuming
        ports of the parent or of elements inside it. An input owned by a parent may affect
        every output of the parent that its children provide.

        `edge` says whether a connection is an edge, definitely or possibly; by default, by
        the kinds it names literally. The registry, which knows how kinds refine each other,
        supplies its own.
        """
        if edge is not None:
            return self._compose(element_id, kind, edge)
        cached = self._relations.get((element_id, kind))
        if cached is None:
            cached = self._compose(element_id, kind, lambda c: _names(c, kind))
            self._relations[element_id, kind] = cached
        return cached

    def _compose(
        self, element_id: str, kind: str, edge: Callable[[Connection], Step | None]
    ) -> Mapping[str, Relation]:
        scope = {element_id, *self.descendants(element_id)}
        # Port → its direct influences, each definite (True) or only possible (False).
        inward: defaultdict[str, dict[str, bool]] = defaultdict(dict)

        def add(port: str, influence: str, definite: bool) -> None:
            inward[port][influence] = inward[port].get(influence, False) or definite

        for connection in self.connections.values():
            source = self.ports.get(connection.from_port)
            target = self.ports.get(connection.to_port)
            inside = source and target and source.element in scope and target.element in scope
            step = edge(connection) if inside else None
            if step is not None:
                add(connection.to_port, connection.from_port, step == "definite")
        for owner in scope:
            inputs, outputs = self._inputs_outputs(self.boundary(owner))
            owned = set(self.ports_of(owner))
            for port_id in outputs & owned:
                listed = self.ports[port_id].affected_by.get(kind)
                if listed is None:
                    for influence in inputs | {UNMODELLED}:
                        add(port_id, influence, False)
                else:
                    for influence in listed & (self.inputs_within(owner) | {UNMODELLED}):
                        add(port_id, influence, True)
            if self.children(owner):
                # An input the parent owns hasn't been delegated, so it may reach any of the
                # parent's outputs whose relation comes from its children.
                for port_id in inputs & owned:
                    for output in outputs - owned:
                        add(output, port_id, False)
        inputs, outputs = self._inputs_outputs(self.boundary(element_id))
        ends = inputs | {UNMODELLED}
        relation: dict[str, Relation] = {}
        for output in sorted(outputs):
            possible = _reach(output, inward, definite_only=False)
            definite = _reach(output, inward, definite_only=True)
            relation[output] = Relation(frozenset(definite & ends), frozenset(possible & ends))
        return relation

    def inputs_within(self, element_id: str) -> set[str]:
        """Consuming ports owned by an element or its descendants: what its lists may name."""
        return {
            port_id
            for owner in (element_id, *self.descendants(element_id))
            for port_id in self.ports_of(owner)
            if self.ports[port_id].direction == "consumes"
        }

    def _inputs_outputs(self, port_ids: tuple[str, ...]) -> tuple[set[str], set[str]]:
        inputs = {p for p in port_ids if self.ports[p].direction == "consumes"}
        return inputs, set(port_ids) - inputs


def _names(connection: Connection, kind: str) -> Step | None:
    """Whether a connection's kinds include `kind`, by name alone."""
    if kind in connection.kinds.must:
        return "definite"
    if connection.kinds.may is None or kind in connection.kinds.may:
        return "possible"
    return None


def _reach(start: str, inward: Mapping[str, Mapping[str, bool]], definite_only: bool) -> set[str]:
    """Everything that reaches `start` along `inward`, or along its definite steps only."""
    reached: set[str] = set()
    pending = [start]
    while pending:
        for influence, definite in inward.get(pending.pop(), {}).items():
            if (definite or not definite_only) and influence not in reached:
                reached.add(influence)
                pending.append(influence)
    return reached
