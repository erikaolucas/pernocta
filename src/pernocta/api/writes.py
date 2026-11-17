"""The write transaction (api.md §7): a changed model checked in memory, then written.

Operations that write records (the authoring slice's, ADR 0034 §3) make the change and hand
the changed model here. It is loaded as it would be, refused if that fails, and written
only if no file changed meanwhile; the result says what the write added and resolved.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from pernocta.api import reading
from pernocta.api.errors import InvalidChange, StaleWrite
from pernocta.api.results import Ref, WriteResult
from pernocta.model.model import Model
from pernocta.problems import Finding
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


def findings_difference(
    before: Iterable[Finding], after: Iterable[Finding]
) -> tuple[tuple[Finding, ...], tuple[Finding, ...]]:
    """Findings added and resolved, compared without lines: they shift with every write."""

    def key(f: Finding) -> tuple[object, ...]:
        where = f.location
        return (f.code, f.severity, f.message, where.file, where.record, where.field)

    old, new = list(before), list(after)
    old_count, new_count = Counter(map(key, old)), Counter(map(key, new))
    added = _take(new, new_count - old_count, key)
    resolved = _take(old, old_count - new_count, key)
    return added, resolved


def _take(
    findings: list[Finding], wanted: Counter[tuple[object, ...]], key: Any
) -> tuple[Finding, ...]:
    taken: list[Finding] = []
    for finding in findings:
        k = key(finding)
        if wanted[k] > 0:
            wanted[k] -= 1
            taken.append(finding)
    return tuple(taken)


def reference(project: ProjectResult, context: str, record_type: str, key: str) -> Ref:
    """A record of the model, or of the project's templates, as a reference."""
    model = project.project.model if context == "model" else project.project.templates
    return reading.reference(model, context, record_type, key)
