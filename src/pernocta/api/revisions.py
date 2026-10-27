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
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pernocta.api.results import ChangesResult, Ref, RevisionResult
from pernocta.authoring import STEMS
from pernocta.files import Recording
from pernocta.project import ProjectResult
from pernocta.store.problems import Problem
from pernocta.vocabulary import PROJECT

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
        added, changed, removed = _records(session, previous, result)
        from pernocta.api.writes import findings_difference

        found, resolved = findings_difference(previous.findings, result.findings)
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


def _records(
    session: Session, old: ProjectResult, new: ProjectResult
) -> tuple[tuple[Ref, ...], tuple[Ref, ...], tuple[Ref, ...]]:
    added: list[Ref] = []
    changed: list[Ref] = []
    removed: list[Ref] = []
    spaces = (
        ("model", old.project.model, new.project.model),
        (PROJECT, old.project.templates, new.project.templates),
    )
    for context, before, after in spaces:
        for record_type, stem in STEMS.items():
            was: Mapping[str, Any] = getattr(before, stem)
            now: Mapping[str, Any] = getattr(after, stem)
            for key in sorted(now.keys() - was.keys()):
                added.append(session._ref(after, context, record_type, key))  # pyright: ignore[reportPrivateUsage]
            for key in sorted(now.keys() & was.keys()):
                if now[key] != was[key]:
                    changed.append(session._ref(after, context, record_type, key))  # pyright: ignore[reportPrivateUsage]
            for key in sorted(was.keys() - now.keys()):
                removed.append(session._ref(before, context, record_type, key))  # pyright: ignore[reportPrivateUsage]
    was_r, now_r = old.project.requirements, new.project.requirements
    added += [Ref(k, "requirement", "model", None) for k in sorted(now_r.keys() - was_r.keys())]
    changed += [
        Ref(k, "requirement", "model", None)
        for k in sorted(now_r.keys() & was_r.keys())
        if now_r[k] != was_r[k]
    ]
    removed += [Ref(k, "requirement", "model", None) for k in sorted(was_r.keys() - now_r.keys())]
    return tuple(added), tuple(changed), tuple(removed)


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
