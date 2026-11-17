"""A git commit's files, read in place of the working tree's (ADR 0029 §1, ADR 0034 §2).

`files` reads through a `Tree` while one is active, so a project loads as it was at a
commit, by the same code that loads it from disk. The tree's paths come from one
`git ls-tree`, and file contents from a `git cat-file --batch` kept open while the tree is
used. A commit never changes, so nothing read from it is recorded for staleness.

Symbolic links and submodules are left out: neither can be followed inside a commit.
"""

from __future__ import annotations

import os
import subprocess
import weakref
from collections.abc import Iterable
from pathlib import Path
from typing import IO, Literal

type Kind = Literal["file", "dir"] | None

BLOB_MODES = ("100644", "100755")
TIMEOUT = 60


class GitError(Exception):
    """git failed, or a revision names no commit."""


def run(directory: Path, *args: str) -> bytes:
    """git's standard output; GitError with its last line of errors if it fails."""
    try:
        done = subprocess.run(
            ["git", *args], cwd=directory, capture_output=True, check=False, timeout=TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError(f"git didn't run: {error}") from error
    if done.returncode != 0:
        message = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(message[-1] if message else f"git {args[0]} failed")
    return done.stdout


def git(directory: Path, *args: str) -> str:
    return run(directory, *args).decode("utf-8", "surrogateescape")


def toplevel(directory: Path) -> Path:
    """The root of the git working tree holding `directory`."""
    return Path(git(directory, "rev-parse", "--show-toplevel").strip())


def commit_of(root: Path, rev: str) -> str:
    """The full SHA of the commit `rev` names in the repository at `root`."""
    if rev.startswith("-"):
        raise GitError(f"{rev!r} isn't a revision")
    try:
        found = git(
            root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}"
        )
    except GitError as error:
        raise GitError(f"{rev!r} names no commit") from error
    return found.strip()


def normal(path: Path) -> Path:
    """An absolute path without `.` or `..`, not resolving links: paths in a commit may not
    exist on disk."""
    return Path(os.path.normpath(os.path.abspath(path)))


class Tree:
    """The files of one commit under `root`, the repository's top level. Paths under any of
    `outside` (the packs directory, the grammar cache) are not the commit's: they stay on
    disk, as they are for the working tree."""

    def __init__(self, root: Path, commit: str, outside: Iterable[Path] = ()) -> None:
        self.root = normal(root)
        self.commit = commit
        self._outside = tuple(normal(p) for p in outside)
        self._blobs: dict[str, str] = {}  # relative path → blob SHA
        self._listings: dict[str, list[str]] = {"": []}  # relative directory → names
        listed = run(root, "ls-tree", "-r", "-z", "--full-tree", commit)
        for entry in listed.split(b"\0"):
            if not entry:
                continue
            info, _, raw_path = entry.partition(b"\t")
            mode, _, rest = info.decode("ascii").partition(" ")
            if mode not in BLOB_MODES:
                continue  # a link or a submodule
            path = raw_path.decode("utf-8", "surrogateescape")
            self._blobs[path] = rest.rpartition(" ")[2]
            self._add(path)
        for names in self._listings.values():
            names.sort()
        self._process: subprocess.Popen[bytes] | None = None
        self._finalizer = weakref.finalize(self, _stop, [None])

    def _add(self, path: str) -> None:
        parent, _, name = path.rpartition("/")
        siblings = self._listings.setdefault(parent, [])
        new_parent = not siblings and parent != ""
        siblings.append(name)
        if new_parent:
            self._add(parent)

    def relative(self, path: Path) -> str | None:
        """`path` relative to the root, with `/`, if the commit holds it; None if it is read
        from disk."""
        absolute = normal(path)
        if any(absolute == o or absolute.is_relative_to(o) for o in self._outside):
            return None
        if not absolute.is_relative_to(self.root):
            return None
        relative = absolute.relative_to(self.root).as_posix()
        return "" if relative == "." else relative

    def kind(self, relative: str) -> Kind:
        if relative in self._blobs:
            return "file"
        return "dir" if relative in self._listings else None

    def listing(self, relative: str) -> tuple[str, ...] | None:
        names = self._listings.get(relative)
        return None if names is None else tuple(names)

    def read(self, relative: str) -> bytes:
        blob = self._blobs.get(relative)
        if blob is None:
            message = "Is a directory" if relative in self._listings else "No such file"
            raise FileNotFoundError(f"{message} in commit {self.commit[:12]}: {relative}")
        process = self._cat_file()
        stdin, stdout = _pipes(process)
        stdin.write(blob.encode("ascii") + b"\n")
        stdin.flush()
        header = stdout.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise OSError(f"git cat-file can't read {relative} in commit {self.commit[:12]}")
        data = stdout.read(int(header[2]))
        stdout.read(1)  # the newline after the contents
        return data

    def _cat_file(self) -> subprocess.Popen[bytes]:
        if self._process is None or self._process.poll() is not None:
            self._process = subprocess.Popen(
                ["git", "cat-file", "--batch"],
                cwd=self.root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            self._finalizer.detach()
            self._finalizer = weakref.finalize(self, _stop, [self._process])
        return self._process

    def close(self) -> None:
        """Stop `git cat-file`; it starts again if the tree is read again."""
        self._finalizer()
        self._process = None


def _pipes(process: subprocess.Popen[bytes]) -> tuple[IO[bytes], IO[bytes]]:
    assert process.stdin is not None and process.stdout is not None
    return process.stdin, process.stdout


def _stop(holder: list[subprocess.Popen[bytes] | None]) -> None:
    process = holder[0]
    if process is None or process.poll() is not None:
        return
    assert process.stdin is not None
    process.stdin.close()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
