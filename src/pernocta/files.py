"""File access for loading, recorded so that a long-lived session knows when what it
loaded is stale (phase 3, 3b).

Everything a load reads goes through these functions: file contents, existence checks
and directory listings. While a `Cache` is active they are recorded, and the cache's
result stays valid exactly while every recording still holds; pure steps (parsing one
file, loading one pack) are memoized by content. With no cache active, these are plain
reads, and nothing is kept.

A file whose modification time is within `RACY_SECONDS` of when it was read is compared
by content when it is checked again, since a change within one tick of the clock leaves
its size and time alone: git's "racily clean" rule.

Within `from_tree`, files under a git commit's root are read from the commit instead
(`pernocta.gittree`, ADR 0029 §1), and nothing is recorded for them: a commit never changes.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from pernocta.gittree import Tree

RACY_SECONDS = 2.0

type Kind = Literal["file", "dir"] | None


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class _Read:
    size: int
    mtime_ns: int
    digest: str
    racy: bool


@dataclass
class Recording:
    """What one load read, listed and checked."""

    reads: dict[Path, _Read | None] = field(default_factory=dict[Path, "_Read | None"])
    kinds: dict[Path, Kind] = field(default_factory=dict[Path, Kind])
    listings: dict[Path, tuple[str, ...] | None] = field(
        default_factory=dict[Path, "tuple[str, ...] | None"]
    )
    values: dict[str, tuple[Callable[[], object], object]] = field(
        default_factory=dict[str, "tuple[Callable[[], object], object]"]
    )

    def holds(self) -> bool:
        """Whether everything recorded is still as it was."""
        for path, read in self.reads.items():
            if not _same_read(path, read):
                return False
        for path, kind in self.kinds.items():
            if _kind(path) != kind:
                return False
        for path, names in self.listings.items():
            if _listing(path) != names:
                return False
        return all(getter() == value for getter, value in self.values.values())

    def changed(self, before: Recording | None) -> set[Path]:
        """The files read, or listed, differently from `before`: what a revision changed."""
        if before is None:
            return set()
        found: set[Path] = set()
        for path in self.reads.keys() | before.reads.keys():
            new, old = self.reads.get(path), before.reads.get(path)
            if (new and new.digest) != (old and old.digest):
                found.add(path)
        for path in self.listings.keys() & before.listings.keys():
            new_names, old_names = set(self.listings[path] or ()), set(before.listings[path] or ())
            found.update(path / name for name in new_names ^ old_names)
        return found

    def directories(self) -> set[Path]:
        """The directories to watch for this load's inputs: each one listed, and the
        nearest existing directory above each file read or checked."""
        found: set[Path] = {p for p, names in self.listings.items() if names is not None}
        for path in (*self.reads, *self.kinds):
            directory = path.parent
            while not directory.is_dir() and directory != directory.parent:
                directory = directory.parent
            found.add(directory)
        return found


def _same_read(path: Path, read: _Read | None) -> bool:
    try:
        stat = path.stat()
    except OSError:
        return read is None
    if read is None:
        return False
    if not read.racy and (stat.st_size, stat.st_mtime_ns) == (read.size, read.mtime_ns):
        return True
    try:
        return digest(path.read_bytes()) == read.digest
    except OSError:
        return False


def _kind(path: Path) -> Kind:
    if path.is_file():
        return "file"
    if path.is_dir():
        return "dir"
    return None


def _listing(path: Path) -> tuple[str, ...] | None:
    try:
        return tuple(sorted(os.listdir(path)))
    except OSError:
        return None


class Cache:
    """A session's memory of its last load: what it read, and pure results by content."""

    def __init__(self) -> None:
        self.recording: Recording | None = None
        self.result: object = None
        self._memo: dict[tuple[object, ...], object] = {}
        self._used: set[tuple[object, ...]] = set()
        self._used_before: set[tuple[object, ...]] = set()

    def valid(self) -> bool:
        return self.recording is not None and self.recording.holds()

    @contextmanager
    def loading(self, record: bool = True) -> Generator[None]:
        """Within it, file access is recorded (unless `record` is false) and memos are
        used. Memos neither this load nor the one before used are dropped afterwards."""
        recording = Recording() if record else None
        if record:
            # Until this load succeeds, nothing vouches for the last result.
            self.recording, self.result = None, None
        token = _active.set(_Active(self, recording))
        try:
            yield
        finally:
            _active.reset(token)
            keep = self._used | self._used_before
            self._memo = {k: v for k, v in self._memo.items() if k in keep}
            self._used_before, self._used = self._used, set()
        if recording is not None:
            self.recording = recording

    def keep(self, result: object) -> None:
        self.result = result

    def memo(self, key: tuple[object, ...], compute: Callable[[], object]) -> object:
        self._used.add(key)
        if key not in self._memo:
            self._memo[key] = compute()
        return self._memo[key]


@dataclass(frozen=True)
class _Active:
    cache: Cache
    recording: Recording | None
    values: dict[str, object] = field(default_factory=dict[str, object])  # this load's


_active: ContextVar[_Active | None] = ContextVar("pernocta_files_active", default=None)


def _recording() -> Recording | None:
    active = _active.get()
    return None if active is None else active.recording


# ---- a git commit's files (ADR 0029 §1)

_tree: ContextVar[Tree | None] = ContextVar("pernocta_files_tree", default=None)


@contextmanager
def from_tree(tree: Tree) -> Generator[None]:
    """Within it, paths under `tree.root` are read from its commit."""
    token = _tree.set(tree)
    try:
        yield
    finally:
        _tree.reset(token)


def _in_tree(path: Path) -> tuple[Tree, str] | None:
    tree = _tree.get()
    if tree is None or (relative := tree.relative(path)) is None:
        return None
    return tree, relative


def committed(path: Path) -> bool:
    """Whether `path` is read from a git commit, not from disk."""
    return _in_tree(path) is not None


# ---- reading


def read_bytes(path: Path) -> bytes:
    if (found := _in_tree(path)) is not None:
        tree, relative = found
        return tree.read(relative)
    recording = _recording()
    if recording is None:
        return path.read_bytes()
    try:
        before = time.time_ns()
        stat = path.stat()
        data = path.read_bytes()
    except OSError:
        recording.reads[path] = None
        raise
    racy = before - stat.st_mtime_ns < RACY_SECONDS * 1e9
    recording.reads[path] = _Read(stat.st_size, stat.st_mtime_ns, digest(data), racy)
    return data


def read_text(path: Path, encoding: str = "utf-8") -> str:
    return read_bytes(path).decode(encoding)


def is_file(path: Path) -> bool:
    return _kind_of(path) == "file"


def is_dir(path: Path) -> bool:
    return _kind_of(path) == "dir"


def exists(path: Path) -> bool:
    return _kind_of(path) is not None


def _kind_of(path: Path) -> Kind:
    if (found := _in_tree(path)) is not None:
        tree, relative = found
        return tree.kind(relative)
    kind = _kind(path)
    recording = _recording()
    if recording is not None:
        recording.kinds[path] = kind
    return kind


def iterdir(path: Path) -> list[Path]:
    """The entries of a directory, sorted by name; none if it isn't one."""
    if (found := _in_tree(path)) is not None:
        tree, relative = found
        return [path / name for name in tree.listing(relative) or ()]
    names = _listing(path)
    recording = _recording()
    if recording is not None:
        recording.listings[path] = names
    return [path / name for name in names or ()]


def walk(root: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    """Like `os.walk`, sorted and without following links, with each listing recorded.
    Callers may prune the directory list in place, as with `os.walk`."""
    if (found := _in_tree(root)) is not None:
        yield from _walk_tree(root, *found)
        return
    for directory, subdirectories, names in os.walk(root):
        here = Path(directory)
        subdirectories.sort()
        names.sort()
        recording = _recording()
        if recording is not None:
            recording.listings[here] = tuple(sorted([*subdirectories, *names]))
        yield here, subdirectories, names


def _walk_tree(
    root: Path, tree: Tree, relative: str
) -> Iterator[tuple[Path, list[str], list[str]]]:
    if tree.kind(relative) != "dir":
        return
    pending = [(root, relative)]
    while pending:
        here, at = pending.pop(0)
        entries = tree.listing(at) or ()
        prefix = f"{at}/" if at else ""
        subdirectories = [n for n in entries if tree.kind(prefix + n) == "dir"]
        names = [n for n in entries if tree.kind(prefix + n) == "file"]
        yield here, subdirectories, names
        pending[:0] = [(here / d, prefix + d) for d in subdirectories]  # top-down, depth first


def value[T](key: str, getter: Callable[[], T]) -> T:
    """Something besides files that a load depends on, such as the grammars available. One
    load asks once for each key."""
    active = _active.get()
    if active is None:
        return getter()
    if key in active.values:
        return cast(T, active.values[key])
    found = active.values[key] = getter()
    if active.recording is not None:
        active.recording.values[key] = (cast(Callable[[], object], getter), found)
    return found


def memo[T](key: tuple[object, ...], compute: Callable[[], T]) -> T:
    """`compute()`, or its result from an earlier load with the same key. Keys must name
    everything the result depends on, by content: results are shared between loads, and
    must not be changed by their users."""
    active = _active.get()
    if active is None:
        return compute()
    return cast(T, active.cache.memo(key, cast(Callable[[], Any], compute)))
