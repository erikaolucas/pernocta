"""Views and scenes in the API (api.md §4.15, ADR 0021 §6–§8): scenes, entering elements,
moving boxes, following changes, and laying views out.

Layout is phase 3's stand-in until 3f (`pernocta.views.geometry`): new views and elements
are placed in rows, and `layout` places again what it is asked to, the same way.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING

from pernocta import authoring
from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import EnterResult, FollowResult, Ref, SceneResult, WriteResult
from pernocta.model.ids import new_id
from pernocta.model.model import Model
from pernocta.model.records import Box, View
from pernocta.project import ProjectResult
from pernocta.views import drawn, primary_view
from pernocta.views.geometry import Geometry, Point
from pernocta.views.scene import Scene, build_scene
from pernocta.views.structure import Mode, Structure

if TYPE_CHECKING:
    from pernocta.api.session import Session

ROOT = "root"  # the project's top view (ADR 0021 §1)
VIEW_REF = re.compile(r"view:([a-z][a-z0-9_]*)")


def resolve_view(project: ProjectResult, text: str) -> Ref | None:
    """`view:<name>`: a view by its name, unique among views (S3)."""
    match = VIEW_REF.fullmatch(text)
    if match is None:
        return None
    name = match.group(1)
    for view in sorted(project.project.model.views.values(), key=lambda v: v.id):
        if view.name == name:
            return Ref(view.id, "view", "model", None)
    raise UnknownReference(text, f"no view named {name}")


def scene_of(
    session: Session,
    project: ProjectResult,
    view: View,
    model: Model | None = None,
    mode: Mode | None = None,
    reveal: Iterable[str] = (),
    fresh: frozenset[str] = frozenset(),
    forced: Mapping[str, Point] | None = None,
) -> Scene:
    registry = project.registry

    def icon(kind: str) -> str | None:
        if kind in registry.kinds and registry.icon(kind) is not None:
            return f"pernocta://icon/{kind}"
        return None

    return build_scene(
        model or project.project.model,
        view,
        mode,
        reveal,
        findings=project.findings,
        icon=icon,
        revision=session._revisions.number,  # pyright: ignore[reportPrivateUsage]
        fresh=fresh,
        forced=forced,
    )


def scene(session: Session, ref: str, mode: Mode | None, reveal: Iterable[str]) -> SceneResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    view = _view(session, project, ref)
    if mode not in (None, "centered", "focused"):
        raise UsageError(f"a view is drawn centered or focused, not {mode!r}")
    revealed = [_element(session, project, r) for r in reveal]
    return SceneResult(scene_of(session, project, view, mode=mode, reveal=revealed).json)


# ---- entering (ADR 0021 §3)


def enter(session: Session, ref: str | None) -> EnterResult:
    """An element's primary view, or the root view for no element; created if missing."""
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    model = project.project.model
    if ref is None:
        existing = next((v for v in model.views.values() if v.name == ROOT), None)
        of = None
    else:
        of = _element(session, project, ref)
        existing = primary_view(model, of)
    if existing is not None:
        return EnterResult(Ref(existing.id, "view", "model", None), created=False)
    taken = {v.name for v in model.views.values()}
    name = ROOT if of is None else _free_name(model.elements[of].name, taken)
    view = View(
        id=new_id("V", set(model.views)),  # pyright: ignore[reportArgumentType]
        name=name,
        of=of,
        primary=of is not None,
        depth=1,
    )
    # Laid out and pinned when it is created (ADR 0021 §3).
    pinned = _pinned(session, project, view, model)
    space = authoring.put(model, "view", pinned)
    from pernocta.api.writes import commit

    written = commit(session, project, "model", space, created=[("view", view.id)])
    return EnterResult(Ref(view.id, "view", "model", None), created=True, write=written)


def _free_name(base: str, taken: set[str]) -> str:
    if base not in taken and base != ROOT:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


def _pinned(
    session: Session,
    project: ProjectResult,
    view: View,
    model: Model,
    only: Iterable[str] | None = None,
) -> View:
    """The view with each drawn element (or each of `only`) laid out as new and stored,
    with what that pushed (ADR 0022 §6, rules 4 and 7)."""
    shown = drawn(model, view)
    fresh = frozenset(shown if only is None else set(only) & shown)
    laid = scene_of(session, project, view, model, fresh=fresh)
    return _stored(view, laid, fresh | laid.geometry.pushed)


def _stored(view: View, laid: Scene, elements: Iterable[str]) -> View:
    """The view with these elements' boxes stored as the scene has them."""
    wanted = set(elements)
    kept = {b for b in view.boxes if b.element not in wanted}
    boxes = {
        Box(e, rect.x, rect.y, rect.width, rect.height)
        for e in sorted(wanted)
        if (rect := laid.relative(e)) is not None and e != laid.structure.frame
    }
    return replace(view, boxes=frozenset(kept | boxes))


# ---- moving boxes (ADR 0022 §6)


def place(
    session: Session,
    ref: str,
    moves: Mapping[str, tuple[int, int]],
    mode: Mode | None,
) -> WriteResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    model = project.project.model
    view = _view(session, project, ref)
    current = scene_of(session, project, view, mode=mode)
    shape, geometry = current.structure, current.geometry
    moved: dict[str, Point] = {}
    for target, (x, y) in moves.items():
        element = _element(session, project, target)
        if element not in shape.drawn:
            raise UsageError(f"view {view.name} doesn't draw {target!r}")
        rel = geometry.relative[element]
        container = shape.containers.get(element, frozenset())
        if element in geometry.fallbacks:
            container = frozenset({geometry.fallbacks[element]})
        origin = geometry.origins.get(container)
        if origin is None:
            raise UsageError(f"{target!r} has no place to move in, in view {view.name}")
        # Snapped (grid units are integers) and kept inside the container (ADR 0022 §3).
        dx, dy = max(0, x - origin.x) - rel.x, max(0, y - origin.y) - rel.y
        for member in _moving_with(shape, geometry, element):
            was = geometry.relative[member]
            moved.setdefault(member, Point(max(0, was.x + dx), max(0, was.y + dy)))
    # The moved boxes push what they land on, and everything that moved is written.
    after = scene_of(session, project, view, mode=mode, forced=moved)
    changed = _stored(view, after, set(moved) | after.geometry.pushed)
    from pernocta.api.writes import commit

    return commit(
        session,
        project,
        "model",
        authoring.put(model, "view", changed),
        updated=[("view", view.id)],
    )


def _moving_with(shape: Structure, geometry: Geometry, element: str) -> list[str]:
    """A box, and the rest of its cluster with the elements they share (ADR 0022 §6)."""
    for cluster in shape.clusters:
        if element in cluster and cluster not in geometry.unarranged:
            shared = [
                e
                for e in sorted(shape.drawn)
                if len(shape.parents.get(e, ())) > 1 and shape.parents[e] <= cluster
            ]
            return sorted({*cluster, *shared})
    return [element]


# ---- following changes (ADR 0021 §6)


def follow(session: Session, ref: str, targets: Iterable[str]) -> FollowResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    model = project.project.model
    view = _view(session, project, ref)
    elements = sorted({_element(session, project, t) for t in targets})
    shown = drawn(model, view)
    highlight = tuple(Ref(e, "element", "model", model.path(e)) for e in elements)
    if all(e in shown for e in elements):
        return FollowResult(Ref(view.id, "view", "model", None), None, (), highlight, same=True)
    base = view.of
    if base is None:
        target_of = None
    else:
        # Elements that contain the current one (or are it) and contain every new one: a
        # view shows what is below its element, so a new element's container is above it.
        candidates = {base, *model.ancestors(base)}
        for e in elements:
            candidates &= set(model.ancestors(e))
        nearest = [
            c for c in candidates if not any(c in model.ancestors(d) for d in candidates if d != c)
        ]

        def depth(e: str) -> tuple[int, str]:
            path = model.path(e)
            return (len(path.split(".")) if path else 0, e)

        target_of = min(nearest, key=depth) if nearest else None
    shown_too: set[str] = {*elements, *([base] if base else [])}
    reveal = tuple(
        Ref(e, "element", "model", model.path(e)) for e in sorted(shown_too) if e != target_of
    )
    if target_of is None:
        root = next((v for v in model.views.values() if v.name == ROOT), None)
        if root is None:
            return FollowResult(None, None, reveal, highlight)
        return FollowResult(Ref(root.id, "view", "model", None), None, reveal, highlight)
    existing = primary_view(model, target_of)
    if existing is None:
        enter_ref = Ref(target_of, "element", "model", model.path(target_of))
        return FollowResult(None, enter_ref, reveal, highlight)
    return FollowResult(Ref(existing.id, "view", "model", None), None, reveal, highlight)


# ---- laying out (ADR 0022 §6, rule 7)


def layout(session: Session, ref: str, scope: Iterable[str] | None) -> WriteResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    model = project.project.model
    view = _view(session, project, ref)
    chosen = None if scope is None else {_element(session, project, s) for s in scope}
    cleared = replace(
        view,
        boxes=frozenset(b for b in view.boxes if chosen is not None and b.element not in chosen),
    )
    changed = _pinned(session, project, cleared, model, chosen)
    from pernocta.api.writes import commit

    return commit(
        session,
        project,
        "model",
        authoring.put(model, "view", changed),
        updated=[("view", view.id)],
    )


# ---- placing a new element (ADR 0021 §5, §8)


def placed(
    session: Session,
    project: ProjectResult,
    model: Model,
    element: str,
    view_ref: str | None,
    at: tuple[int, int] | None,
) -> tuple[Model, str | None]:
    """The model with a new element placed in a view: the one given, or its parent's
    primary view, or the root view for a top-level element. Returns the view's ID."""
    if view_ref is not None:
        view: View | None = _view(session, project, view_ref)
    else:
        parents = sorted(model.elements[element].parents)
        if parents:
            view = next((v for p in parents if (v := primary_view(model, p)) is not None), None)
        else:
            view = next((v for v in model.views.values() if v.name == ROOT), None)
    if view is None:
        if at is not None:
            raise UsageError("`at` places an element in a view: give the view")
        return model, None
    view = model.views[view.id]
    if element not in drawn(model, view):
        view = replace(view, elements=view.elements | {element})
    fresh = frozenset({element})
    laid = scene_of(session, project, view, model, fresh=fresh)
    if laid.relative(element) is None:
        return model, None
    if at is not None:
        container = laid.structure.containers.get(element, frozenset())
        origin = laid.geometry.origins.get(container)
        if origin is not None:
            spot = Point(max(0, at[0] - origin.x), max(0, at[1] - origin.y))
            laid = scene_of(session, project, view, model, forced={element: spot})
    # New elements push others out of the way, and what they pushed is written too.
    view = _stored(view, laid, {element} | laid.geometry.pushed)
    return authoring.put(model, "view", view), view.id


# ---- helpers


def _view(session: Session, project: ProjectResult, ref: str) -> View:
    target = session._resolve(project, ref)  # pyright: ignore[reportPrivateUsage]
    if target.record_type != "view" or target.context != "model":
        raise UsageError(f"{ref!r} isn't a view")
    return project.project.model.views[target.id]


def _element(session: Session, project: ProjectResult, ref: str) -> str:
    target = session._resolve(project, ref)  # pyright: ignore[reportPrivateUsage]
    if target.record_type != "element" or target.context != "model":
        raise UsageError(f"{ref!r} isn't an element of the model")
    return target.id
