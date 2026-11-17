"""Views in the API (api.md §4.15, ADR 0021 §1): resolving `view:<name>`. Views are drawn
by exporters (ADR 0027); the core keeps no positions.
"""

from __future__ import annotations

import re

from pernocta.api.errors import UnknownReference
from pernocta.api.results import Ref
from pernocta.project import ProjectResult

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
