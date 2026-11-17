"""Revisions (api.md §4.13): what changed between a session's loads, and watching for
changes on disk (phase 3, 3c).

A session numbers its loads. Each load that finds something different from the last good
one, whether an operation, a write or a watcher started it, becomes a revision: the files
changed, the records added, changed and removed, and the findings added and resolved. A
load that fails becomes an unloadable revision, with its problems; the next good load is
compared with the last good one.
"""

from __future__ import annotations

import os
from collections import deque
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from pernocta.api import compare
from pernocta.api.results import ChangesResult, RevisionResult
from pernocta.files import Recording
from pernocta.problems import Problem
from pernocta.project import ProjectResult

if TYPE_CHECKING:
    from pernocta.api.session import Session

HISTORY = 1000  # revisions kept for `changes`; a client further behind reloads everything


class Revisions:
    def __init__(self) -> None:
        self.number = 0
        self.history: deque[RevisionResult] = deque(maxlen=HISTORY)
        self.good: ProjectResult | None = None
        self.good_recording: Recording | None = None
        self.problems: tuple[Problem, ...] | None = None  # while the project doesn't load

    @property
    def current(self) -> RevisionResult | None:
        return self.history[-1] if self.history else None

    def loaded(self, session: Session, result: ProjectResult, recording: Recording | None) -> None:
        previous, before = self.good, self.good_recording
        self.good, self.good_recording = result, recording
        was_unloadable, self.problems = self.problems is not None, None
        if previous is None:
            self._add(RevisionResult(self.number + 1))
            return
        changed_files = recording.changed(before) if recording else set[Path]()
        files = _display(session, changed_files, result.project.config.root)
        compared = compare.records(previous, result)
        added, removed = compared.added, compared.removed
        changed = tuple(c.ref for c in compared.changed)
        found, resolved = compare.findings_difference(previous.findings, result.findings)
        if not (was_unloadable or files or added or changed or removed or found or resolved):
            return
        self._add(
            RevisionResult(
                self.number + 1,
                files=files,
                added=added,
                changed=changed,
                removed=removed,
                findings_added=found,
                findings_resolved=resolved,
            )
        )

    def failed(self, problems: Iterable[Problem]) -> None:
        listed = tuple(problems)
        if listed == self.problems:
            return
        self.problems = listed
        self._add(RevisionResult(self.number + 1, loadable=False, problems=listed))

    def since(self, number: int) -> ChangesResult:
        if number >= self.number:
            return ChangesResult((), self.number)
        oldest = self.history[0].number if self.history else self.number + 1
        if number < oldest - 1:
            return ChangesResult((), self.number, reset=True)
        return ChangesResult(tuple(r for r in self.history if r.number > number), self.number)

    def _add(self, revision: RevisionResult) -> None:
        self.number = revision.number
        self.history.append(revision)


def _display(session: Session, paths: Iterable[Path], root: Path) -> tuple[str, ...]:
    """Paths as results give them: relative to `pernocta/` inside the project, else absolute."""
    shown: set[str] = set()
    pernocta = session.dir.resolve()
    project = root.resolve()
    for path in paths:
        absolute = path.resolve()
        if absolute.is_relative_to(project):
            shown.add(Path(os.path.relpath(absolute, pernocta)).as_posix())
        else:
            shown.add(str(absolute))
    return tuple(sorted(shown))
