"""Structural findings on a loaded model (record-format §6).

These are findings, not load errors, because a git merge can produce them: the model
still loads, and the problems can be shown and fixed.

| Code | Finding |
|---|---|
| D7 | Broken reference |
| S2 | `parent` cycle |
| S3 | Duplicate name (children of one parent, top-level elements of one template, ports |
|    | of one element, views) |
| S4 | A view's `expanded` or `hidden` entry for an element it doesn't draw |
|    | (pernocta.views) |
| S10 | Two primary views of one element, or a primary view of no element (pernocta.views) |
| S5 | Connection whose `from` doesn't produce or whose `to` doesn't consume |
| S6 | Element with both children and bindings (only leaves bind, ADR 0013) |
| S7 | Port owned by an element with children: not yet delegated to a child |
| S8 | Malformed `affected_by` |
| S9 | `affected_by` on a port owned by an element with children |

Requirement references (`satisfies`) are checked with the requirement files
(`pernocta.requirements.links`).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import replace

from pernocta.model.model import Model
from pernocta.model.names import selected_kind
from pernocta.model.records import Port, TemplateEntry
from pernocta.problems import Finding, Location, Severity
from pernocta.vocabulary import UNMODELLED

Locate = Callable[[str], Location]


def integrity_findings(model: Model, locate: Locate) -> list[Finding]:
    findings: list[Finding] = []
    findings += _broken_references(model, locate)
    findings += _cycles(model, locate)
    findings += _duplicate_names(model, locate)
    findings += _ports_and_parents(model, locate)
    return findings


def _broken(locate: Locate, key: str, field: str, what: str, target: str) -> Finding:
    return Finding(
        "D7", Severity.ERROR, f"{what} {target} does not exist", replace(locate(key), field=field)
    )


def _broken_references(model: Model, locate: Locate) -> Iterable[Finding]:
    for element in model.elements.values():
        if element.parent is not None and element.parent not in model.elements:
            yield _broken(locate, element.id, "parent", "parent element", element.parent)
    for port in model.ports.values():
        if port.element not in model.elements:
            yield _broken(locate, port.id, "element", "element", port.element)
        for kind, listed in sorted(port.affected_by.items()):
            for ref in sorted(listed - model.ports.keys() - {UNMODELLED}):
                yield _broken(locate, port.id, f"affected_by.{kind}", "port", ref)
    for connection in model.connections.values():
        if connection.from_port not in model.ports:
            yield _broken(locate, connection.id, "from", "port", connection.from_port)
        if connection.to_port not in model.ports:
            yield _broken(locate, connection.id, "to", "port", connection.to_port)
    for invariant in model.invariants.values():
        for field, refs in (
            ("from", invariant.from_refs),
            ("to", invariant.to_refs),
            ("within", invariant.within),
            ("unless_through", invariant.unless_through),
        ):
            for ref in sorted(refs):
                if selected_kind(ref) is not None:
                    continue  # a kind, which the registry checks (D7)
                if ref not in model.elements and ref not in model.ports:
                    what = "element" if ref.startswith("E-") else "port"
                    yield _broken(locate, invariant.id, field, what, ref)
    holders: list[tuple[str, frozenset[TemplateEntry]]] = [
        (record.id, record.templates)
        for records in (model.elements, model.ports, model.connections, model.invariants)
        for record in records.values()
    ]
    for key, entries in holders:
        for instance in sorted({e.instance for e in entries} - model.instances.keys()):
            yield _broken(locate, key, "templates", "instance", instance)
    for view in model.views.values():
        if view.of is not None and view.of not in model.elements:
            yield _broken(locate, view.id, "of", "element", view.of)
        for field, keys in (
            ("elements", view.elements),
            ("expanded", view.expanded),
            ("hidden", view.hidden),
        ):
            for element_id in sorted(keys - model.elements.keys()):
                yield _broken(locate, view.id, field, "element", element_id)
    # What each view draws, and its primary views (ADR 0021): S4, S10. Imported here, since
    # views use the store's problems, and the store's package imports this module.
    from pernocta.views import view_findings

    yield from view_findings(model, locate)


def _cycles(model: Model, locate: Locate) -> Iterable[Finding]:
    """One finding per group of elements that contain each other, at its earliest ID."""
    reported: set[str] = set()
    for element_id in sorted(model.elements):
        if element_id in reported:
            continue
        cycle = model.cycle(element_id)
        if cycle is None:
            continue
        # Everything on a cycle through this element, and on cycles through those.
        group = {element_id}
        pending = [element_id]
        while pending:
            for other in model.ancestors(pending.pop()):
                if other not in group and element_id in model.ancestors(other):
                    group.add(other)
                    pending.append(other)
        reported.update(group)
        yield Finding(
            "S2",
            Severity.ERROR,
            f"`parent` cycle: {' → '.join(cycle)}",
            replace(locate(element_id), field="parent"),
        )


def _duplicates(
    groups: dict[tuple[object, str], list[str]], locate: Locate, what: str
) -> Iterable[Finding]:
    reported: set[tuple[str, ...]] = set()
    for (_, name), keys in sorted(groups.items(), key=lambda item: sorted(item[1])):
        if len(keys) > 1 and tuple(sorted(keys)) not in reported:
            reported.add(tuple(sorted(keys)))
            first, *others = sorted(keys)
            yield Finding(
                "S3",
                Severity.WARNING,
                f"{what} name {name!r} is also used by {', '.join(others)}",
                replace(locate(first), field="name"),
            )


def _duplicate_names(model: Model, locate: Locate) -> Iterable[Finding]:
    siblings: defaultdict[tuple[object, str], list[str]] = defaultdict(list)
    for element in model.elements.values():
        # In a template context, top-level elements are siblings within their template.
        parent = element.parent or ("template", model.template_of.get(element.id))
        siblings[(parent, element.name)].append(element.id)
    yield from _duplicates(siblings, locate, "sibling element")

    ports: defaultdict[tuple[object, str], list[str]] = defaultdict(list)
    for port in model.ports.values():
        ports[(port.element, port.name)].append(port.id)
    yield from _duplicates(ports, locate, "port")

    views: defaultdict[tuple[object, str], list[str]] = defaultdict(list)
    for view in model.views.values():
        views[(None, view.name)].append(view.id)
    yield from _duplicates(views, locate, "view")


def _ports_and_parents(model: Model, locate: Locate) -> Iterable[Finding]:
    for connection in sorted(model.connections.values(), key=lambda c: c.id):
        source, target = model.ports.get(connection.from_port), model.ports.get(connection.to_port)
        if source is not None and source.direction != "produces":
            yield Finding(
                "S5",
                Severity.ERROR,
                f"`from` port {source.id} consumes; a connection starts at a producing port",
                replace(locate(connection.id), field="from"),
            )
        if target is not None and target.direction != "consumes":
            yield Finding(
                "S5",
                Severity.ERROR,
                f"`to` port {target.id} produces; a connection ends at a consuming port",
                replace(locate(connection.id), field="to"),
            )
    for element in sorted(model.elements.values(), key=lambda e: e.id):
        if element.binds and model.children(element.id):
            yield Finding(
                "S6",
                Severity.ERROR,
                "an element with children can't bind to code; its children's bindings are its code",
                replace(locate(element.id), field="binds"),
            )
    for port in sorted(model.ports.values(), key=lambda p: p.id):
        if port.element in model.elements and model.children(port.element):
            yield Finding(
                "S7",
                Severity.INFO,
                "owned by an element with children: not yet delegated to a child",
                replace(locate(port.id), field="element"),
            )
        yield from _affected_by(model, port, locate)


def _affected_by(model: Model, port: Port, locate: Locate) -> Iterable[Finding]:
    if not port.affected_by:
        return
    if port.direction != "produces":
        where = replace(locate(port.id), field="affected_by")
        yield Finding("S8", Severity.WARNING, "only producing ports list what affects them", where)
        return
    if port.element in model.elements and model.children(port.element):
        yield Finding(
            "S9",
            Severity.WARNING,
            "lists what affects a port not yet delegated to a child: a claim no code backs yet",
            replace(locate(port.id), field="affected_by"),
        )
    allowed = model.inputs_within(port.element)
    for kind, listed in sorted(port.affected_by.items()):
        where = replace(locate(port.id), field=f"affected_by.{kind}")
        for ref in sorted(listed - {UNMODELLED}):
            if ref in model.ports and ref not in allowed:
                yield Finding(
                    "S8",
                    Severity.WARNING,
                    f"{ref} is not a consuming port of this element or of one inside it",
                    where,
                )
