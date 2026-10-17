"""Structural findings on a loaded model (record-format §6).

These are findings, not load errors, because a git merge can produce them: the model
still loads, and the problems can be shown and fixed.

| Code | Finding |
|---|---|
| D7 | Broken reference |
| S2 | `parent` cycle |
| S3 | Duplicate name (siblings, ports of one element, views) |
| S4 | View position for an element not in the view |

Requirement references (`satisfies`) are checked once requirement files are loaded.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import replace

from pernocta.model.model import Model
from pernocta.store.problems import Finding, Location, Severity

Locate = Callable[[str], Location]


def integrity_findings(model: Model, locate: Locate) -> list[Finding]:
    findings: list[Finding] = []
    findings += _broken_references(model, locate)
    findings += _cycles(model, locate)
    findings += _duplicate_names(model, locate)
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
    for connection in model.connections.values():
        if connection.from_port not in model.ports:
            yield _broken(locate, connection.id, "from", "port", connection.from_port)
        if connection.to_port not in model.ports:
            yield _broken(locate, connection.id, "to", "port", connection.to_port)
    for view in model.views.values():
        for element_id in sorted(view.elements - model.elements.keys()):
            yield _broken(locate, view.id, "elements", "element", element_id)
        for position in sorted(view.positions, key=lambda p: p.element):
            if position.element not in view.elements:
                yield Finding(
                    "S4",
                    Severity.WARNING,
                    f"position given for {position.element}, which is not in the view",
                    replace(locate(view.id), field="positions"),
                )


def _cycles(model: Model, locate: Locate) -> Iterable[Finding]:
    reported: set[str] = set()
    for element_id in sorted(model.elements):
        if element_id in reported or not model.in_cycle(element_id):
            continue
        cycle = [element_id]
        current = model.elements[element_id].parent
        while current is not None and current != element_id:
            cycle.append(current)
            current = model.elements[current].parent
        reported.update(cycle)
        path = " → ".join([*cycle, element_id])
        yield Finding(
            "S2",
            Severity.ERROR,
            f"`parent` cycle: {path}",
            replace(locate(element_id), field="parent"),
        )


def _duplicates(
    groups: dict[tuple[object, str], list[str]], locate: Locate, what: str
) -> Iterable[Finding]:
    for (_, name), keys in sorted(groups.items(), key=lambda item: sorted(item[1])):
        if len(keys) > 1:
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
        siblings[(element.parent, element.name)].append(element.id)
    yield from _duplicates(siblings, locate, "sibling element")

    ports: defaultdict[tuple[object, str], list[str]] = defaultdict(list)
    for port in model.ports.values():
        ports[(port.element, port.name)].append(port.id)
    yield from _duplicates(ports, locate, "port")

    views: defaultdict[tuple[object, str], list[str]] = defaultdict(list)
    for view in model.views.values():
        views[(None, view.name)].append(view.id)
    yield from _duplicates(views, locate, "view")
