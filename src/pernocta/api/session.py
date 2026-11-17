"""Sessions (api.md §2): one project, loaded, kept and loaded again when it changes.

A session is what operations run on. It keeps the project it loaded and its revisions
(api.md §4.13), watches its files, and reads records through `pernocta.api.reading`. What
an operation does with the project is the operation's, in its slice (ADR 0034 §3).

It also loads the project as it was at a git revision (`at`), from the commit's files
(ADR 0029 §1), and keeps the last few it loaded: a commit never changes.
"""

from __future__ import annotations

import contextlib
import threading
from collections import OrderedDict
from collections.abc import Generator, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

import watchfiles

from pernocta import files, format_version, gittree
from pernocta.api import reading, revisions, states
from pernocta.api.errors import AlreadyExists, ProjectLoadError, ProjectNotFound, UsageError
from pernocta.api.results import (
    ChangesResult,
    GetResult,
    InitResult,
    Json,
    ListResult,
    Ref,
    RevisionResult,
)
from pernocta.code import grammars
from pernocta.model.names import is_snake_name
from pernocta.problems import Finding, Location, Problem
from pernocta.project import ProjectResult, load_project
from pernocta.registry.directory import default_packs_dir
from pernocta.registry.lock import write_lock
from pernocta.store import LoadError
from pernocta.vocabulary import PROJECT

PERNOCTA_DIR = "pernocta"
CONFIG = "pernocta.toml"
MODEL = "model"
SNAPSHOTS = 8  # projects at git revisions a session keeps


@dataclass(frozen=True)
class Actor:
    """Who makes a change (api.md §7): a person, or an agent with its host and model."""

    kind: Literal["person", "agent"]
    name: str
    model: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("person", "agent"):
            raise UsageError(f"an actor is a person or an agent, not {self.kind!r}")
        if not self.name:
            raise UsageError("an actor has a name")


@dataclass(frozen=True)
class Snapshot:
    """The project as it was at a git revision (ADR 0029 §1)."""

    rev: str  # as it was asked for
    commit: str  # the full SHA it names
    project: ProjectResult | None  # None: the commit doesn't hold the project

    def loaded(self, session_dir: Path) -> ProjectResult:
        """The project, or `ProjectLoadError` if the commit doesn't hold it."""
        if self.project is None:
            message = f"the project isn't in commit {self.commit[:12]}"
            raise ProjectLoadError(
                [Problem(Location(file=Path(session_dir.name)), message)], self.rev
            )
        return self.project

    def revision(self) -> Json:
        return {"rev": self.rev, "commit": self.commit}


def open_project(start: Path | None = None, packs_dir: Path | None = None) -> Session:
    """The project in `start` or the nearest directory above it (api.md §2)."""
    begin = (start or Path.cwd()).resolve()
    for directory in (begin, *begin.parents):
        if directory.name == PERNOCTA_DIR and (directory / CONFIG).is_file():
            return Session(directory, packs_dir)
        if (directory / PERNOCTA_DIR / CONFIG).is_file():
            return Session(directory / PERNOCTA_DIR, packs_dir)
    raise ProjectNotFound(begin)


def init(directory: Path, name: str = "project", actor: Actor | None = None) -> InitResult:
    """A new, empty project in `directory` (api.md §4.1); nothing else is read or changed."""
    del actor  # recorded by the change journal, which doesn't exist yet (api.md §7)
    if not is_snake_name(name):
        raise UsageError(f"a project name is snake_case, not {name!r}")
    root = directory / PERNOCTA_DIR
    if root.exists():
        raise AlreadyExists(root)
    (root / MODEL).mkdir(parents=True)
    (root / CONFIG).write_text(
        "# pernocta project configuration. Format: docs/spec/record-format.md.\n"
        f"{format_version.LINE}\n"
        "[project]\n"
        f'name = "{name}"\n\n'
        "[packs]\n",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text(".cache/\n", encoding="utf-8")
    write_lock(root, [])
    written = (CONFIG, ".gitignore", MODEL, "packs.lock")
    return InitResult(tuple(f"{PERNOCTA_DIR}/{path}" for path in written))


class Session:
    """One project. Every operation sees the files as they are when it starts (api.md §2).
    A session keeps what it loaded, and loads again only what changed (`pernocta.files`)."""

    def __init__(self, pernocta_dir: Path, packs_dir: Path | None = None) -> None:
        self.dir = pernocta_dir
        self.packs_dir = packs_dir or default_packs_dir()
        self._cache = files.Cache()
        self._revisions = revisions.Revisions()
        self._snapshots: OrderedDict[str, tuple[gittree.Tree, ProjectResult | None]] = OrderedDict()

    # ---- loading

    def load(self) -> ProjectResult:
        """The project as its files are now: what the session kept, if nothing changed."""
        cache = self._cache
        if cache.valid() and isinstance(cache.result, ProjectResult):
            return cache.result
        try:
            with cache.loading():
                result = load_project(self.dir, self.packs_dir)
        except LoadError as error:
            self._revisions.failed(error.problems)
            raise ProjectLoadError(error.problems) from error
        cache.keep(result)
        self._revisions.loaded(self, result, cache.recording)
        return result

    def memos(self) -> AbstractContextManager[None]:
        """Loads of files as they would be (a write's check) share the session's memos,
        but say nothing about the files on disk, so they aren't recorded."""
        return self._cache.loading(record=False)

    # ---- git revisions (ADR 0029 §1)

    @contextmanager
    def at(self, rev: str) -> Generator[Snapshot]:
        """The project as it was at the git revision `rev` (a ref, a SHA, `HEAD~1`).
        Within it, files under the repository are read from that commit, so what is read
        from the project's code there is the commit's too. Raises `UsageError` if `rev`
        names no commit, and `ProjectLoadError` if the project didn't load there. A commit
        that doesn't hold the project, from before it existed, gives no project."""
        tree, project = self._snapshot(rev)
        try:
            with files.from_tree(tree):
                yield Snapshot(rev, tree.commit, project)
        finally:
            tree.close()

    def state(self, rev: str | None = None) -> states.State:
        """The project and its code, to compare (`pernocta.api.compare`): at the git revision
        `rev`, or as the working tree is now. The code is read here, while the state's files
        are the ones read."""
        if rev is None:
            return states.state(self.load())
        with self.at(rev) as snapshot:
            return states.state(snapshot.project, snapshot.revision())

    def _snapshot(self, rev: str) -> tuple[gittree.Tree, ProjectResult | None]:
        try:
            root = gittree.toplevel(self.dir)
            commit = gittree.commit_of(root, rev)
        except gittree.GitError as error:
            raise UsageError(f"can't read the project at {rev!r}: {error}") from error
        if commit in self._snapshots:
            self._snapshots.move_to_end(commit)
            return self._snapshots[commit]
        outside = [self.packs_dir]
        if isinstance(source := grammars.current(), grammars.LanguagePack):
            outside.append(source.cache_dir)
        tree = gittree.Tree(root, commit, outside)
        project = None
        try:
            with self._cache.loading(record=False), files.from_tree(tree):
                if files.is_file(self.dir / CONFIG):
                    project = load_project(self.dir, self.packs_dir)
        except LoadError as error:
            raise ProjectLoadError(error.problems, rev) from error
        finally:
            tree.close()
        self._snapshots[commit] = (tree, project)
        if len(self._snapshots) > SNAPSHOTS:
            self._snapshots.popitem(last=False)
        return tree, project

    # ---- revisions (api.md §4.13)

    @property
    def revision_number(self) -> int:
        """The current revision's number, without looking for changes."""
        return self._revisions.number

    def refresh(self) -> RevisionResult | None:
        """Load again if anything changed; the new revision, if that made one."""
        before = self._revisions.number
        with contextlib.suppress(ProjectLoadError):
            self.load()
        current = self._revisions.current
        return current if current is not None and current.number != before else None

    def revision(self) -> RevisionResult:
        """The current revision, after looking for changes."""
        self.refresh()
        current = self._revisions.current
        assert current is not None
        return current

    def changes(self, since: int) -> ChangesResult:
        """The revisions after `since`; `reset` if it is too old to say."""
        self.refresh()
        return self._revisions.since(since)

    def watch(
        self, stop: threading.Event | None = None, step_ms: int = 100
    ) -> Iterator[RevisionResult]:
        """Revisions as files change on disk, until `stop` is set, starting with one made
        since the session's last load, if it had one. Events are gathered until `step_ms`
        pass without one; once a second, the session also looks for changes nothing
        signalled. Not thread-safe: use the session only from this thread."""
        loaded = self._revisions.current is not None
        if (first := self.refresh()) is not None and loaded:
            yield first
        while stop is None or not stop.is_set():
            watched = self.watched()
            for _ in watchfiles.watch(
                *watched,
                step=step_ms,
                stop_event=stop,
                recursive=False,
                rust_timeout=1000,
                yield_on_timeout=True,
            ):
                revision = self.refresh()
                if revision is not None:
                    yield revision
                if self.watched() != watched:
                    break  # the inputs moved: watch the new set

    def watched(self) -> list[Path]:
        """The directories `watch` watches: those of every file the last load read."""
        recording = self._cache.recording or self._revisions.good_recording
        found = recording.directories() if recording is not None else set[Path]()
        found.add(self.dir)
        source = grammars.current()
        if isinstance(source, grammars.LanguagePack) and source.cache_dir.is_dir():
            found.add(source.cache_dir)
        return sorted(p for p in found if p.is_dir())

    # ---- reading (api.md §3, §4.3, §4.4)

    def resolve(self, ref: str) -> Ref:
        resolved = reading.resolve(self.load(), ref)
        return Ref(resolved.id, resolved.record_type, resolved.context, resolved.path, ref)

    def get(self, ref: str, depth: int = 1) -> GetResult:
        """One record and its neighbourhood (`reading.get`); `<ref>@<rev>`, as it was at a
        git revision."""
        base, rev = reading.split_revision(ref)
        if rev is None:
            return reading.get(self.load(), ref, depth)
        with self.at(rev) as snapshot:
            found = reading.get(snapshot.loaded(self.dir), base, depth)
            return replace(found, revision=snapshot.revision())

    def list(
        self,
        record_type: str,
        context: str = "model",
        cursor: str | None = None,
        limit: int = 100,
        query: str | None = None,
    ) -> ListResult:
        """Records of one type, a page at a time (`reading.list_records`)."""
        return reading.list_records(self.load(), record_type, context, cursor, limit, query)


__all__ = ["PROJECT", "Actor", "Finding", "Session", "Snapshot", "init", "open_project"]
