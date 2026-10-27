"""Writing an instance of a template (ADR 0017 §2, structure-format §3.2), in one step.

An instance is an instance root, following the template root, and an image of each record
of the template: its elements, their ports, the connections between those ports, and the
invariants over them. Existing records can be assigned as images, so an instance can be
written around elements that exist already; the rest are created, copied from the
template. With `copy`, nothing gets a `templates` entry: the result is a starting point
that keeps no link to the template.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pernocta.authoring import put
from pernocta.model.model import Model
from pernocta.model.records import Connection, Element, Invariant, Port, TemplateEntry
from pernocta.vocabulary import UNMODELLED


class InstanceError(ValueError):
    """An instance that can't be written as asked."""


@dataclass(frozen=True)
class Parts:
    """A template's records, from its root (as the template checks find them)."""

    elements: tuple[str, ...]  # the root's descendants, without the root
    ports: tuple[str, ...]
    connections: tuple[str, ...]
    invariants: tuple[str, ...]


def parts(template: Model, root: str) -> Parts:
    elements = {root, *template.descendants(root)}
    ports = {p for e in elements for p in template.ports_of(e)}
    return Parts(
        elements=tuple(sorted(elements - {root})),
        ports=tuple(sorted(ports)),
        connections=tuple(
            c.id
            for c in sorted(template.connections.values(), key=lambda c: c.id)
            if c.from_port in ports and c.to_port in ports
        ),
        invariants=tuple(
            i.id
            for i in sorted(template.invariants.values(), key=lambda i: i.id)
            if (i.from_refs | i.to_refs | i.within | i.unless_through) <= elements | ports
        ),
    )


@dataclass(frozen=True)
class Instance:
    model: Model
    created: tuple[tuple[str, str], ...]  # (record type, ID), in the order written
    updated: tuple[tuple[str, str], ...]


def instantiate(
    model: Model,
    template: Model,
    owner: str,
    root: str,
    name: str,
    parents: frozenset[str],
    assign: Mapping[str, str],
    copy: bool,
    new_id: Callable[[str], str],
) -> Instance:
    """`model` with an instance of the template rooted at `root` (in `owner`'s context).

    `assign` maps template record IDs to existing records of `model` that become their
    images. `new_id(prefix)` gives a fresh ID each time it is called.
    """
    root_element = template.elements[root]
    if root_element.parents:
        raise InstanceError(f"{owner}:{root} is not a template root: it has parents")
    found = parts(template, root)
    known = {*found.elements, *found.ports, *found.connections}
    for key in assign:
        if key not in known:
            raise InstanceError(
                f"{owner}:{key} isn't an element, port or connection of the template {owner}:{root}"
            )
    created: list[tuple[str, str]] = []
    updated: list[tuple[str, str]] = []
    instance_root = new_id("E")
    image: dict[str, str] = {root: instance_root}

    def entry(key: str) -> frozenset[TemplateEntry]:
        if copy:
            return frozenset()
        return frozenset({TemplateEntry(f"{owner}:{key}", None if key == root else instance_root)})

    model = put(
        model,
        "element",
        Element(
            id=instance_root,
            name=name,
            kinds=root_element.kinds,
            parents=parents,
            templates=entry(root),
            attrs=root_element.attrs,
        ),
    )
    created.append(("element", instance_root))

    def followed(record: Any, key: str, **changes: Any) -> Any:
        return dataclasses.replace(record, templates=record.templates | entry(key), **changes)

    # Elements, from the top down, so that each one's template parents have images.
    for key in _top_down(template, root, found.elements):
        source = template.elements[key]
        wanted = frozenset(image[p] for p in source.parents if p in image)
        if key in assign:
            existing = _existing(model.elements, assign[key], "element", owner, key)
            model = put(
                model, "element", followed(existing, key, parents=existing.parents | wanted)
            )
            image[key] = existing.id
            updated.append(("element", existing.id))
            continue
        image[key] = new_id("E")
        model = put(
            model,
            "element",
            Element(
                id=image[key],
                name=source.name,
                kinds=source.kinds,
                parents=wanted,
                templates=entry(key),
                attrs=source.attrs,
            ),
        )
        created.append(("element", image[key]))

    for key in found.ports:
        source = template.ports[key]
        if key in assign:
            existing = _existing(model.ports, assign[key], "port", owner, key)
            if existing.element != image[source.element] or existing.direction != source.direction:
                raise InstanceError(
                    f"port {existing.id} can't image {owner}:{key}: an image is a "
                    f"{source.direction} port of {image[source.element]}"
                )
            image[key] = existing.id
            model = put(model, "port", followed(existing, key))
            updated.append(("port", existing.id))
            continue
        image[key] = new_id("P")
    # Ports are written once all have images, since `affected_by` names other ports.
    for key in found.ports:
        if key in assign:
            continue
        source = template.ports[key]
        affected = {
            kind: frozenset(p if p == UNMODELLED else image.get(p, p) for p in inputs)
            for kind, inputs in source.affected_by.items()
        }
        port = Port(
            id=image[key],
            element=image[source.element],
            name=source.name,
            direction=source.direction,
            kinds=source.kinds,
            type=source.type,
            templates=entry(key),
            affected_by=affected,
            attrs=source.attrs,
        )
        model = put(model, "port", port)
        created.append(("port", port.id))

    for key in found.connections:
        source = template.connections[key]
        ends = (image[source.from_port], image[source.to_port])
        if key in assign:
            existing = _existing(model.connections, assign[key], "connection", owner, key)
            if (existing.from_port, existing.to_port) != ends:
                raise InstanceError(
                    f"connection {existing.id} can't image {owner}:{key}: an image connects "
                    f"{ends[0]} to {ends[1]}"
                )
            model = put(model, "connection", followed(existing, key))
            updated.append(("connection", existing.id))
            continue
        connection = Connection(
            id=new_id("C"),
            from_port=ends[0],
            to_port=ends[1],
            kinds=source.kinds,
            type=source.type,
            phase=source.phase,
            templates=entry(key),
            attrs=source.attrs,
        )
        model = put(model, "connection", connection)
        created.append(("connection", connection.id))

    for key in found.invariants:
        source = template.invariants[key]

        def mapped(refs: frozenset[str]) -> frozenset[str]:
            return frozenset(image[r] for r in refs)

        # A copy, as strong as its template (ADR 0017 §6); requirements stay the template's.
        invariant = Invariant(
            id=new_id("I"),
            kind=source.kind,
            shape=source.shape,
            from_refs=mapped(source.from_refs),
            to_refs=mapped(source.to_refs),
            within=mapped(source.within),
            unless_through=mapped(source.unless_through),
            templates=entry(key),
        )
        model = put(model, "invariant", invariant)
        created.append(("invariant", invariant.id))
    return Instance(model, tuple(created), tuple(updated))


def _top_down(template: Model, root: str, elements: tuple[str, ...]) -> list[str]:
    """The elements ordered so that each comes after its parents within the template."""
    inside = set(elements) | {root}
    placed: set[str] = {root}
    ordered: list[str] = []
    remaining = list(elements)
    while remaining:
        ready = [
            e
            for e in remaining
            if all(p in placed for p in template.elements[e].parents if p in inside)
        ]
        if not ready:  # a cycle (S2): place the rest by ID
            ready = remaining
        for key in ready:
            placed.add(key)
            ordered.append(key)
        remaining = [e for e in remaining if e not in placed]
    return ordered


def _existing[R](records: Mapping[str, R], key: str, what: str, owner: str, of: str) -> R:
    record = records.get(key)
    if record is None:
        raise InstanceError(f"{key} isn't a {what} of the model, so it can't image {owner}:{of}")
    return record
