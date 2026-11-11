"""Views in the API (api.md §4.15, ADR 0021 §1): resolving `view:<name>`, and adding a new
element to a view. Views are drawn by exporters (ADR 0027); the core keeps no positions.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING

from pernocta import authoring
from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import Ref
from pernocta.model.model import Model
from pernocta.model.records import View
from pernocta.project import ProjectResult
from pernocta.views import drawn, primary_view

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


def placed(
    session: Session,
    project: ProjectResult,
    model: Model,
    element: str,
    view_ref: str | None,
) -> tuple[Model, str | None]:
    """The model with a new element added to a view: the one given, or its parent's
    primary view, or the root view for a top-level element. The view lists the element
    only if it wouldn't draw it anyway. Returns the view's ID if the view changed."""
    if view_ref is not None:
        view: View | None = _view(session, project, view_ref)
    else:
        parent = model.elements[element].parent
        if parent is not None:
            view = primary_view(model, parent)
        else:
            view = next((v for v in model.views.values() if v.name == ROOT), None)
    if view is None:
        return model, None
    view = model.views[view.id]
    if element in drawn(model, view):
        return model, None
    view = replace(view, elements=view.elements | {element})
    return authoring.put(model, "view", view), view.id


def _view(session: Session, project: ProjectResult, ref: str) -> View:
    target = session._resolve(project, ref)  # pyright: ignore[reportPrivateUsage]
    if target.record_type != "view" or target.context != "model":
        raise UsageError(f"{ref!r} isn't a view")
    return project.project.model.views[target.id]
