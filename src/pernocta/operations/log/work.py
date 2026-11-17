"""The commits that changed a record, or its element's code, newest first (ADR 0034 §2).

History is read from git, one commit at a time against its first parent, without loading
the project at each commit: a commit's records are its record files' TOML tables, compared
by key, and a requirement is its front matter and its text. So commits from older format
versions read as well as current ones.

- **With a reference,** a commit is listed when it changed that record, or a file the code
  of that element, or of its descendants, is in: the files its bindings name in the
  working tree, as `git log -- <file>` would. The reference is resolved in the working
  tree.
- **Without one,** every commit that changed a record of the model, the project's
  templates or the requirements.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, cast

from pernocta import gittree
from pernocta.api import reading
from pernocta.api.errors import UsageError
from pernocta.api.results import Json, Ref, Result
from pernocta.api.states import state
from pernocta.requirements import FILE_NAME, parts

if TYPE_CHECKING:
    from pernocta.api.session import Session
    from pernocta.project import ProjectResult

type Change = Literal["added", "changed", "removed"]
KEYED_BY_NAME = ("kind", "type")


@dataclass(frozen=True)
class RecordEntry:
    """A record a commit added, changed or removed."""

    record_type: str
    key: str  # its ID, or a kind's or type's name
    context: str  # `model`, or `custom` for the project's templates
    change: Change
    fields: tuple[str, ...] = ()  # what changed, for a changed record; `text` for a requirement's
    path: str | None = None  # its path in the working tree, if it has one there

    def json(self) -> Json:
        return {
            "record_type": self.record_type,
            "key": self.key,
            "context": self.context,
            "path": self.path,
            "change": self.change,
            "fields": list(self.fields),
        }


@dataclass(frozen=True)
class LogEntry:
    commit: gittree.Commit
    records: tuple[RecordEntry, ...]
    code: tuple[str, ...]  # files of the element's code it changed, from the repository's root

    def json(self) -> Json:
        c = self.commit
        return {
            "commit": c.sha,
            "author": c.author,
            "date": c.date,
            "subject": c.subject,
            "records": [r.json() for r in self.records],
            "code": list(self.code),
        }


@dataclass(frozen=True)
class LogResult(Result):
    ref: Ref | None
    entries: tuple[LogEntry, ...]
    more: bool  # whether older commits were left out for the limit

    def body(self) -> Json:
        return {
            "ref": None if self.ref is None else self.ref.object(),
            "entries": [e.json() for e in self.entries],
            "more": self.more,
        }

    def summary(self) -> str:
        what = "" if self.ref is None else f" of {self.ref.summary()}"
        more = ", and older ones" if self.more else ""
        return f"{len(self.entries)} commits{what}{more}"


def log(session: Session, ref: str | None = None, limit: int = 20) -> LogResult:
    project = session.load()
    try:
        root = gittree.toplevel(session.dir)
    except gittree.GitError as error:
        raise UsageError(f"there is no history to read: {error}") from error
    pernocta = _relative(root, session.dir)
    target = reading.resolve(project, ref) if ref is not None else None
    if target is None:
        records = [pernocta]
    elif target.record_type == "requirement":
        records = [f"{pernocta}/requirements"]
    else:
        records = [f"{pernocta}/model", f"{pernocta}/templates"]
    code: set[str] = set()
    if target is not None and target.record_type == "element" and target.context == "model":
        working = state(project)
        project_root = project.project.config.root
        for element in (target.id, *project.project.model.descendants(target.id)):
            code |= {_relative(root, project_root / u.file) for u in working.units(element)}
    objects = gittree.Objects(root)
    entries: list[LogEntry] = []
    more = False
    try:
        for commit in gittree.history(root, [*records, *sorted(code)]):
            changed = [_named(project, r) for r in _records(objects, commit, pernocta, records)]
            if target is not None:
                changed = [r for r in changed if r.key == target.id]
            touched = tuple(sorted(path for _, path in commit.files if path in code))
            if not changed and not touched:
                continue
            if len(entries) == limit:
                more = True
                break
            entries.append(LogEntry(commit, tuple(changed), touched))
    except gittree.GitError as error:
        raise UsageError(f"can't read the history: {error}") from error
    finally:
        objects.close()
    return LogResult(target, tuple(entries), more)


def _named(project: ProjectResult, record: RecordEntry) -> RecordEntry:
    """`record` with its path in the working tree, where it is an element or port of the
    model still."""
    model = project.project.model
    if record.context != "model":
        return record
    if record.record_type == "element" and record.key in model.elements:
        return replace(record, path=model.path(record.key))
    if record.record_type == "port" and record.key in model.ports:
        return replace(record, path=model.port_path(record.key))
    return record


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


# ---- records at a commit


def _records(
    objects: gittree.Objects, commit: gittree.Commit, pernocta: str, under: Iterable[str]
) -> list[RecordEntry]:
    """The records a commit added, changed and removed, among the files it changed under
    `under`: by type and key, as their tables or files compare."""
    before: dict[tuple[str, str, str], Any] = {}
    after: dict[tuple[str, str, str], Any] = {}
    prefixes = tuple(f"{u}/" for u in under)
    for status, path in commit.files:
        if not path.startswith(prefixes):
            continue
        relative = PurePosixPath(path).relative_to(pernocta)
        if status != "A" and commit.parent is not None:
            before |= _read(objects.read(f"{commit.parent}:{path}"), relative)
        if status != "D":
            after |= _read(objects.read(f"{commit.sha}:{path}"), relative)
    entries: list[RecordEntry] = []
    for key in sorted(before.keys() | after.keys()):
        record_type, context, name = key
        if key not in before:
            entries.append(RecordEntry(record_type, name, context, "added"))
        elif key not in after:
            entries.append(RecordEntry(record_type, name, context, "removed"))
        elif before[key] != after[key]:
            fields = _fields(before[key], after[key])
            entries.append(RecordEntry(record_type, name, context, "changed", fields))
    return entries


def _read(data: bytes | None, relative: PurePosixPath) -> dict[tuple[str, str, str], Any]:
    """The records one file holds: (type, context, key) → its table, or a requirement's
    front matter and text."""
    if data is None:
        return {}
    text = data.decode("utf-8", "replace")
    top = relative.parts[0] if relative.parts else ""
    if top == "requirements" and relative.suffix == ".md":
        front, body = parts(text)
        named = FILE_NAME.fullmatch(relative.name)
        key = front.get("id") if front else None
        key = key if isinstance(key, str) else (named.group(1) if named else relative.stem)
        return {("requirement", "model", key): ({**(front or {})}, body)}
    if top not in ("model", "templates") or relative.suffix != ".toml":
        return {}
    try:
        tables = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {}
    context = "custom" if top == "templates" else "model"
    found: dict[tuple[str, str, str], Any] = {}
    for record_type, items in tables.items():
        if not isinstance(items, list):
            continue  # `format`, and anything else that isn't records
        for item in cast(list[object], items):
            if not isinstance(item, dict):
                continue
            table = cast(dict[str, Any], item)
            key = table.get("name" if record_type in KEYED_BY_NAME else "id")
            if isinstance(key, str):
                found[record_type, context, key] = table
    return found


def _fields(before: Any, after: Any) -> tuple[str, ...]:
    if isinstance(before, tuple):  # a requirement: front matter, text
        old_front, old_body = cast(tuple[Mapping[str, Any], str], before)
        new_front, new_body = cast(tuple[Mapping[str, Any], str], after)
        changed = _differing(old_front, new_front)
        return (*changed, "text") if old_body != new_body else changed
    return _differing(cast(Mapping[str, Any], before), cast(Mapping[str, Any], after))


def _differing(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[str, ...]:
    order = [*after, *(key for key in before if key not in after)]
    return tuple(key for key in order if before.get(key) != after.get(key))
