"""The write transaction (api.md §7): a changed model checked in memory, then written.

Operations that write records (the authoring slice's, ADR 0034 §3) make the change and hand
the changed model here. It is loaded as it would be, refused if that fails, and written
only if no file changed meanwhile; the result says what the write added and resolved.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from pernocta.api import reading
from pernocta.api.compare import findings_difference
from pernocta.api.errors import InvalidChange, StaleWrite
from pernocta.api.results import Ref, WriteResult
from pernocta.model.model import Model
from pernocta.project import ProjectResult, load_project
from pernocta.store import LoadError, ModelStore
from pernocta.store.store import StaleFiles

if TYPE_CHECKING:
    from pernocta.api.session import Session


def commit(
    session: Session,
    project: ProjectResult,
    context: str,
    space: Model,
    created: Iterable[tuple[str, str]] = (),
    updated: Iterable[tuple[str, str]] = (),
    removed: Iterable[Ref] = (),
) -> WriteResult:
    """Check the changed project in memory, then write it (api.md §7). `created` and
    `updated` name records by type and key; `removed`, by the references they had."""
    store = ModelStore(session.dir)
    if context == "model":
        changes = store.changes(space)
    else:
        changes = store.changes(project.project.model, space)
    try:
        with session.memos():
            after = load_project(session.dir, session.packs_dir, overrides=changes)
    except LoadError as error:
        raise InvalidChange(
            "the change would leave the project unable to load, so nothing was written",
            error.problems,
        ) from error
    try:
        files = store.write(changes, expected=project.project.files)
    except StaleFiles as error:
        raise StaleWrite([f.as_posix() for f in error.files]) from error
    added, resolved = findings_difference(project.findings, after.findings)
    session.refresh()  # the write is a revision at once (api.md §4.13)
    return WriteResult(
        created=tuple(reference(after, context, t, k) for t, k in created),
        updated=tuple(reference(after, context, t, k) for t, k in updated),
        removed=tuple(removed),
        files=tuple(f.as_posix() for f in files),
        findings_added=added,
        findings_resolved=resolved,
        revision=session.revision_number,
    )


def reference(project: ProjectResult, context: str, record_type: str, key: str) -> Ref:
    """A record of the model, or of the project's templates, as a reference."""
    model = project.project.model if context == "model" else project.project.templates
    return reading.reference(model, context, record_type, key)
