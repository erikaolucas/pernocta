"""States of a project, as a comparison takes them (ADR 0029 §1, §2): a loaded project, or
none, and its code, read while the state's files are the ones read.

A state's code is what its bindings name, by digest: a `path:` binding's files whole, a
symbol binding's definitions as their text. With the digests of every file a language pack
includes, that is all a comparison needs to say which elements' code changed and which
changed files no element binds, without reading anything again. A revision's code is read
within `Session.at`, so it is the commit's.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from pernocta import files
from pernocta.api.results import Json
from pernocta.code.index import matching_files
from pernocta.code.syntax import Range
from pernocta.project import ProjectResult


@dataclass(frozen=True, order=True)
class Unit:
    """A piece of bound code: a whole file, or a definition in one."""

    file: str  # relative to the project root, with `/`
    symbol: str | None = None  # None: the whole file, as a `path:` binding names it


@dataclass(frozen=True)
class Bound:
    """What one binding names in one state."""

    resolves: str | None  # `yes`, `no` or `unknown`; None where no scheme can tell
    units: Mapping[Unit, str]  # each piece of code it names, by digest


@dataclass(frozen=True)
class State:
    project: ProjectResult | None  # None: the project isn't there
    revision: Json | None = None  # `rev` and `commit` for a git revision; None: working tree
    bindings: Mapping[tuple[str, str], Bound] = field(
        default_factory=dict[tuple[str, str], Bound]
    )  # (element ID, binding) → what it names
    files: Mapping[str, str] = field(default_factory=dict[str, str])  # included file → digest

    def units(self, element: str) -> dict[Unit, str]:
        """Every piece of code the element's bindings name, by digest."""
        found: dict[Unit, str] = {}
        for (key, _), bound in self.bindings.items():
            if key == element:
                found.update(bound.units)
        return found


def state(project: ProjectResult | None, revision: Json | None = None) -> State:
    """`project` and its code, read now: for a revision, within `Session.at`."""
    if project is None:
        return State(None, revision)
    root = project.project.config.root
    index = project.code
    texts: dict[str, bytes | None] = {}

    def read(file: str) -> bytes | None:
        if file not in texts:
            try:
                texts[file] = files.read_bytes(root / file)
            except OSError:
                texts[file] = None
        return texts[file]

    def digest(data: bytes | None) -> str:
        return "unreadable" if data is None else files.digest(data)

    bindings: dict[tuple[str, str], Bound] = {}
    for element in sorted(project.project.model.elements.values(), key=lambda e: e.id):
        for binding in sorted(element.binds):
            scheme, _, value = binding.partition(":")
            if scheme == "path":
                matched = matching_files(root, value)
                units = {Unit(f): digest(read(f)) for f in matched}
                bindings[element.id, binding] = Bound("yes" if matched else "no", units)
                continue
            resolution = index.resolve(binding) if index is not None else None
            if resolution is None:
                bindings[element.id, binding] = Bound(None, {})
                continue
            units = {
                Unit(d.file, d.symbol): digest(_span(read(d.file), d.range))
                for d in resolution.definitions
            }
            bindings[element.id, binding] = Bound(resolution.answer.value, units)
    included = sorted({f for paths in (index.files.values() if index else ()) for f in paths})
    return State(project, revision, bindings, {f: digest(read(f)) for f in included})


def _span(data: bytes | None, span: Range) -> bytes | None:
    """The text a range covers: lines and columns from 1, columns in code points."""
    if data is None:
        return None
    lines = data.decode("utf-8", "surrogateescape").split("\n")
    start, end = span.start, span.end
    if start.line == end.line:
        text = lines[start.line - 1][start.column - 1 : end.column - 1]
    else:
        middle = lines[start.line : end.line - 1]
        first = lines[start.line - 1][start.column - 1 :]
        last = lines[end.line - 1][: end.column - 1] if end.line <= len(lines) else ""
        text = "\n".join([first, *middle, last])
    return text.encode("utf-8", "surrogateescape")
