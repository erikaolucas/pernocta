"""An immutable snapshot of the whole structure model, with navigation indexes."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property

from pernocta.model.records import Connection, Element, Kind, Port, Protocol, TypeDef, View


@dataclass(frozen=True)
class Model:
    """All records, keyed by ID or name.

    Files store only each element's `parent`; the children index is derived here so
    that both directions can be navigated.
    """

    elements: Mapping[str, Element] = field(default_factory=dict[str, Element])
    ports: Mapping[str, Port] = field(default_factory=dict[str, Port])
    connections: Mapping[str, Connection] = field(default_factory=dict[str, Connection])
    views: Mapping[str, View] = field(default_factory=dict[str, View])
    protocols: Mapping[str, Protocol] = field(default_factory=dict[str, Protocol])
    kinds: Mapping[str, Kind] = field(default_factory=dict[str, Kind])
    types: Mapping[str, TypeDef] = field(default_factory=dict[str, TypeDef])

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

    def ancestors(self, element_id: str) -> tuple[str, ...]:
        """Parent, grandparent, … outwards. Stops early at a cycle or a missing parent."""
        chain: list[str] = []
        seen = {element_id}
        current = self.elements.get(element_id)
        while current is not None and current.parent is not None and current.parent not in seen:
            chain.append(current.parent)
            seen.add(current.parent)
            current = self.elements.get(current.parent)
        return tuple(chain)

    def in_cycle(self, element_id: str) -> bool:
        """Whether this element is itself part of a `parent` cycle."""
        seen: set[str] = set()
        current = self.elements.get(element_id)
        while current is not None and current.parent is not None and current.id not in seen:
            seen.add(current.id)
            if current.parent == element_id:
                return True
            current = self.elements.get(current.parent)
        return False

    def path(self, element_id: str) -> str | None:
        """Dotted name path, e.g. `quakelog.event_store`.

        None if the element is missing, or its ancestry has a missing parent or a cycle.
        """
        names: list[str] = []
        seen: set[str] = set()
        current = self.elements.get(element_id)
        while current is not None and current.id not in seen:
            seen.add(current.id)
            names.append(current.name)
            if current.parent is None:
                return ".".join(reversed(names))
            current = self.elements.get(current.parent)
        return None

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
