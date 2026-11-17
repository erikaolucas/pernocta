"""Exporting (api.md §4.17, ADR 0027): the model as a LikeC4 workspace, as files for `out`
(by default `pernocta/.cache/likec4/`). Derived, never read back, and canonical: the same
model gives the same text, byte for byte. Nothing is written here."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pernocta.api import names, reading
from pernocta.api.results import Json, Result
from pernocta.check.stats import stats as model_stats
from pernocta.operations.export_likec4 import likec4

if TYPE_CHECKING:
    from pernocta.api.session import Session

FORMAT = "likec4"


@dataclass(frozen=True)
class ExportResult(Result):
    """An export's files (ADR 0027), to be written under `out`; nothing is written yet."""

    format: str
    out: Path
    files: dict[str, str]  # path relative to `out` → text

    def body(self) -> Json:
        return {"format": self.format, "out": str(self.out), "files": dict(self.files)}

    def summary(self) -> str:
        return f"{self.format}: " + ", ".join(str(self.out / f) for f in sorted(self.files))


def export(session: Session, view: str | None = None, out: Path | None = None) -> ExportResult:
    """The model's files, for `out`. Only `view`'s view, if given."""
    project = session.load()
    model = project.project.model
    if view is None:
        views = tuple(model.views.values())
    else:
        ref = reading.resolve(project, view if view.startswith("view:") else f"view:{view}")
        views = (model.views[ref.id],)
    target = (out or session.dir / ".cache" / FORMAT).resolve()
    source = likec4.Source(
        project.project.config.name or session.dir.resolve().parent.name,
        model,
        project.project.requirements,
        project.findings,
        session.dir.resolve(),
        target,
        views,
        stats=model_stats(project.project, project.code, project.findings),
        icon=functools.partial(names.icon_text, project),
        ancestors=project.registry.kind_ancestors,
    )
    return ExportResult(FORMAT, target, likec4.export(source))
