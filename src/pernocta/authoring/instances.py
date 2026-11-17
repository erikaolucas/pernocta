"""Writing an instance of a template (ADR 0026 §2, structure-format §3.2), in one step.

An instance is an `instance` record naming the template, and an image of each record of
the template: its elements, their ports, the connections between those ports, and the
invariants over them, each with a `templates` entry naming the template record and the
instance. Existing records can be assigned as images, so an instance can be written around
elements that exist already; the rest are created, copied from the template. With `copy`,
there is no instance record and nothing gets a `templates` entry: the result is a starting
point that keeps no link to the template.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pernocta.authoring import in_template, put
from pernocta.model.model import Model
from pernocta.model.names import selected_kind
from pernocta.model.records import (
    Connection,
    Element,
    Instance,
    Invariant,
    LifecycleStatus,
    Port,
    TemplateEntry,
)
from pernocta.vocabulary import UNMODELLED


class InstanceError(ValueError):
    """An instance that can't be written as asked."""


@dataclass(frozen=True)
class Parts:
    """A template's records (as the template checks find them)."""

    elements: tuple[str, ...]
    ports: tuple[str, ...]
    connections: tuple[str, ...]
    invariants: tuple[str, ...]


def parts(template: Model, name: str) -> Parts:
    """The records of the template `name` in a template context."""

    def of[R: Element | Port | Connection | Invariant](records: Mapping[str, R]) -> tuple[str, ...]:
        return tuple(k for k in sorted(records) if template.template_name(records[k]) == name)

    return Parts(
        elements=of(template.elements),
        ports=of(template.ports),
        connections=of(template.connections),
        invariants=of(template.invariants),
    )


@dataclass(frozen=True)
class Written:
    model: Model
    created: tuple[tuple[str, str], ...]  # (record type, ID), in the order written
    updated: tuple[tuple[str, str], ...]


def instantiate(
    model: Model,
    template: Model,
    owner: str,
    name: str,
    parent: str | None,
    assign: Mapping[str, str],
    copy: bool,
    new_id: Callable[[str], str],
    into: str | None = None,
    lifecycle_status: LifecycleStatus | None = None,
) -> Written:
    """`model` with an instance of the template `name` (in `owner`'s context).

    Created top-level elements go under `parent`, or the top level. `assign` maps template
    record IDs to existing records of `model` that become their images. `new_id(prefix)`
    gives a fresh ID each time it is called. `into` is the template written to, when `model`
    is a template context. Created elements get `lifecycle_status`, if given.
    """
    if name not in template.templates():
        raise InstanceError(f"{owner}:{name} isn't a template")
    found = parts(template, name)
    known = {*found.elements, *found.ports, *found.connections}
    for key in assign:
        if key not in known:
            raise InstanceError(
                f"{owner}:{key} isn't an element, port or connection of the template {owner}:{name}"
            )
    created: list[tuple[str, str]] = []
    updated: list[tuple[str, str]] = []
    image: dict[str, str] = {}
    instance_id = None if copy else new_id("T")
    if instance_id is not None:
        model = put(model, "instance", Instance(instance_id, f"{owner}:{name}"))
        if into is not None:
            model = in_template(model, instance_id, into)
        created.append(("instance", instance_id))

    def entry(key: str) -> frozenset[TemplateEntry]:
        if instance_id is None:
            return frozenset()
        return frozenset({TemplateEntry(f"{owner}:{key}", instance_id)})

    def followed(record: Any, key: str) -> Any:
        return dataclasses.replace(record, templates=record.templates | entry(key))

    # Elements, from the top down, so that each one's template parent has an image.
    for key in _top_down(template, found.elements):
        source = template.elements[key]
        wanted = parent if source.parent is None else image[source.parent]
        if key in assign:
            existing = _existing(model.elements, assign[key], "element", owner, key)
            if source.parent is not None and existing.parent != wanted:
                raise InstanceError(
                    f"element {existing.id} can't image {owner}:{key}: an image is inside "
                    f"{wanted}, the image of its template's parent"
                )
            model = put(model, "element", followed(existing, key))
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
                parent=wanted,
                lifecycle_status=lifecycle_status,
                templates=entry(key),
                description=source.description,
                attrs=source.attrs,
            ),
        )
        if wanted is None and into is not None:
            model = in_template(model, image[key], into)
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
            description=source.description,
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
            description=source.description,
            attrs=source.attrs,
        )
        model = put(model, "connection", connection)
        created.append(("connection", connection.id))

    for key in found.invariants:
        source = template.invariants[key]

        def mapped(refs: frozenset[str]) -> frozenset[str]:
            # A kind selection is copied as it is: in the copy it selects the model's.
            return frozenset(image.get(r, r) if selected_kind(r) else image[r] for r in refs)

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
            description=source.description,
        )
        model = put(model, "invariant", invariant)
        created.append(("invariant", invariant.id))
    return Written(model, tuple(created), tuple(updated))


def _top_down(template: Model, elements: tuple[str, ...]) -> list[str]:
    """The elements ordered so that each comes after its parent within the template."""
    inside = set(elements)
    placed: set[str] = set()
    ordered: list[str] = []
    remaining = list(elements)
    while remaining:
        ready = [
            e
            for e in remaining
            if (p := template.elements[e].parent) is None or p not in inside or p in placed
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
