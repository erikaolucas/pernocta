"""Views (ADR 0021, ADR 0022): what a view draws, as pure functions of the model.

| Code | Finding |
|---|---|
| S4 | A view's `boxes`, `expanded` or `hidden` entry for an element it doesn't draw (or |
|    | wouldn't draw anyway), or an `instances` entry that isn't an instance root (warning) |
| S10 | Two primary views of one element, or a primary view of no element (warning) |
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace

from pernocta.model.model import Model
from pernocta.model.records import Element, View
from pernocta.store.problems import Finding, Location, Severity

type Locate = Callable[[str], Location]


def is_instance_root(element: Element) -> bool:
    """An element whose `templates` names a template root (ADR 0017 §2)."""
    return any(entry.root is None for entry in element.templates)


def drawn(model: Model, view: View) -> frozenset[str]:
    """The elements a view draws (ADR 0021 §1), `of` not among them."""
    return _drawn(model, view, hide=True)


def _drawn(model: Model, view: View, hide: bool) -> frozenset[str]:
    elements = model.elements
    found = {e for e in view.elements if e in elements}
    listed = view.elements & elements.keys()

    def hidden_root(key: str) -> bool:
        """An instance root the view doesn't draw as a box: a transient one (ADR 0025), or
        one it draws as an outline instead."""
        return (
            (key in view.instances or key in model.transient)
            and key in elements
            and is_instance_root(elements[key])
            and key not in listed
        )

    def through_roots(level: Iterable[str]) -> list[str]:
        """A level with each instance root it doesn't draw as a box (transient, or
        outlined) replaced by the members that belong nowhere else: such a root doesn't use
        up a level of depth (ADR 0021 §1, revised in 4b.1; ADR 0025). Members with another
        parent are drawn through it."""
        result: set[str] = set()
        stack = list(level)
        while stack:
            element = stack.pop()
            if not hidden_root(element):
                result.add(element)
                continue
            stack.extend(
                child
                for child in model.children(element)
                if all(hidden_root(p) for p in elements[child].parents)
            )
        return sorted(result)

    # Levels below `of`, or below the top of the model: depth 1 is the children.
    if view.of is None:
        level = through_roots(model.children(None))
    else:
        level = through_roots(model.children(view.of)) if view.of in elements else []
    for _ in range(view.depth):
        found.update(level)
        level = through_roots({c for e in level for c in model.children(e)})
    # Expanded elements show their children, also when expansion drew them.
    changed = True
    while changed:
        changed = False
        for key in sorted(view.expanded & found):
            for child in model.children(key):
                if child not in found:
                    found.add(child)
                    changed = True
    if hide:
        removed = {h for h in view.hidden if h in elements}
        removed |= {d for h in removed for d in model.descendants(h)}
        found -= removed - listed
    # Instance roots are drawn like any element (revised in 4b.1), unless they are
    # transient (ADR 0025) or the view draws them as outlines.
    found -= {e for e in found if hidden_root(e)}
    found.discard(view.of or "")
    return frozenset(found)


def view_findings(model: Model, locate: Locate) -> Iterator[Finding]:
    primaries: defaultdict[str, list[str]] = defaultdict(list)
    for view in sorted(model.views.values(), key=lambda v: v.id):
        where = locate(view.id)
        shown = drawn(model, view)
        unhidden = _drawn(model, view, hide=False)
        yield from _s4(view.id, where, "boxes", (b.element for b in view.boxes), shown)
        yield from _s4(view.id, where, "expanded", view.expanded, shown)
        yield from _s4(view.id, where, "hidden", view.hidden, unhidden)
        for key in sorted(view.instances):
            element = model.elements.get(key)
            if element is not None and not is_instance_root(element):
                yield Finding(
                    "S4",
                    Severity.WARNING,
                    f"{key} isn't an instance root, so it can't be drawn as an outline",
                    replace(where, field="instances"),
                )
        if view.primary:
            if view.of is None:
                yield Finding(
                    "S10",
                    Severity.WARNING,
                    "a primary view must be of an element: entering opens it",
                    replace(where, field="primary"),
                )
            else:
                primaries[view.of].append(view.id)
    for element, views in sorted(primaries.items()):
        first, *others = sorted(views)
        for other in others:
            yield Finding(
                "S10",
                Severity.WARNING,
                f"{element} has another primary view, {first}, which entering opens",
                replace(locate(other), field="primary"),
            )


def _s4(
    view: str, where: Location, field: str, keys: Iterable[str], shown: frozenset[str]
) -> Iterator[Finding]:
    for key in sorted(set(keys)):
        if key not in shown:
            yield Finding(
                "S4",
                Severity.WARNING,
                f"`{field}` names {key}, which view {view} doesn't draw",
                replace(where, field=field),
            )


def primary_view(model: Model, element: str) -> View | None:
    """The view entering an element opens: its primary view, the lowest ID if several."""
    found = sorted(
        (v for v in model.views.values() if v.primary and v.of == element), key=lambda v: v.id
    )
    return found[0] if found else None
