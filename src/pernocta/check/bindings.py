"""Drift between the model and the code (ADR 0020 §5): what bindings name, and what no
binding covers.

| Code | Finding |
|---|---|
| D1 | A binding that names nothing: graded by the element's `lifecycle_status` (ADR 0019) |
| D4 | A file a language pack includes, with definitions no element binds (info, per file) |
| D8 | Code that two elements' bindings tie for (ADR 0004, rule 4; warning) |
| D9 | A binding nothing can check: its domain's pack has no working binding |
|    | implementation, or its grammar can't be loaded (error) |

Each piece of code is owned by at most one element (ADR 0004): a symbol binding beats a
path binding, the innermost bound definition wins among symbol bindings, and the most
specific glob among path bindings. What stays tied is D8.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from pernocta.code.bindings import Definition
from pernocta.code.index import CodeIndex, glob_regex, matching_files, specificity
from pernocta.model.records import Element, LifecycleStatus
from pernocta.sets.logic import Answer
from pernocta.store import LoadResult
from pernocta.store.problems import Finding, Location, Severity

_BEFORE = ("proposed", "planning", "requirements_analysis", "design")


def lifecycle_severity(status: LifecycleStatus | None) -> Severity:
    """ADR 0019 §2: how much it matters that an element's binding names nothing."""
    if status is None:
        return Severity.WARNING
    if status in _BEFORE or status == "decommissioned":
        return Severity.INFO
    return Severity.ERROR


@dataclass(frozen=True)
class _Symbol:
    element: str
    binding: str
    domain: str
    definitions: tuple[Definition, ...]


@dataclass(frozen=True)
class _Glob:
    element: str
    binding: str
    glob: str
    files: frozenset[str]


type _Owners = tuple[frozenset[str], frozenset[str]]  # (elements, the bindings that won)


def binding_findings(project: LoadResult, pernocta_dir: Path, index: CodeIndex) -> list[Finding]:
    return _Checker(project, pernocta_dir, index).run()


class _Checker:
    def __init__(self, project: LoadResult, pernocta_dir: Path, index: CodeIndex) -> None:
        self.project = project
        self.pernocta_dir = pernocta_dir
        self.index = index
        self.findings: list[Finding] = []
        self.symbols: list[_Symbol] = []
        self.globs: list[_Glob] = []
        # Ties: the elements, then the bindings involved and an example of the code.
        self.ties: dict[frozenset[str], tuple[set[str], str]] = {}

    def run(self) -> list[Finding]:
        for element in sorted(self.project.model.elements.values(), key=lambda e: e.id):
            for binding in sorted(element.binds):
                self._resolve(element, binding)
        owned = self._ownership()
        self._report_ties()
        self._uncovered(owned)
        return self.findings

    # ---- D1

    def _resolve(self, element: Element, binding: str) -> None:
        scheme, _, value = binding.partition(":")
        where = self._where(element)
        severity = lifecycle_severity(element.lifecycle_status)
        stage = element.lifecycle_status or "not stated"
        if scheme == "path":
            files = matching_files(self.index.root, value)
            if files:
                self.globs.append(_Glob(element.id, binding, value, frozenset(files)))
            else:
                self._d1(severity, f"binding {binding} matches no file (lifecycle: {stage})", where)
            return
        resolution = self.index.resolve(binding)
        if resolution is None:
            # A binding to a domain no pack declares is already an error (K6, D7).
            if (why := self.index.unusable.get(scheme)) is not None:
                self.findings.append(
                    Finding(
                        "D9",
                        Severity.ERROR,
                        f"binding {binding} can't be checked against the code: {why}",
                        where,
                    )
                )
            return
        if resolution.answer is Answer.YES:
            self.symbols.append(_Symbol(element.id, binding, scheme, resolution.definitions))
        elif resolution.answer is Answer.NO:
            reason = f": {resolution.reason}" if resolution.reason else ""
            self._d1(
                severity, f"binding {binding} names nothing{reason} (lifecycle: {stage})", where
            )
        else:
            # A possible problem is at most a warning (partial-knowledge §5).
            capped = Severity.INFO if severity is Severity.INFO else Severity.WARNING
            reason = f": {resolution.reason}" if resolution.reason else ""
            self._d1(capped, f"binding {binding} may name nothing{reason}", where)

    def _d1(self, severity: Severity, message: str, where: Location) -> None:
        self.findings.append(Finding("D1", severity, message, where))

    def _where(self, element: Element) -> Location:
        found = self.project.locate("element", element.id)
        return Location(found.file, found.line, element.id, "binds")

    # ---- ownership (ADR 0004) and D8

    def _ownership(self) -> set[tuple[str, str]]:
        """The (domain, definition key) pairs some element owns."""
        owned: set[tuple[str, str]] = set()
        for domain, index in sorted(self.index.indexes.items()):
            for file in sorted(index.definitions):
                for d in index.definitions[file]:
                    owners = self._symbol_owners(domain, d) or self._glob_owners(d.file)
                    if owners is None:
                        continue
                    owned.add((domain, _key(d)))
                    self._note_tie(owners, f"{domain}:{d.symbol}")
        # Files that only path bindings name, such as data files no language pack reads.
        for path in sorted({f for g in self.globs for f in g.files}):
            if (owners := self._glob_owners(path)) is not None:
                self._note_tie(owners, path)
        return owned

    def _symbol_owners(self, domain: str, d: Definition) -> _Owners | None:
        """Rule 2: among the bound definitions that contain `d`, the innermost wins."""
        candidates = [
            (s, bound)
            for s in self.symbols
            if s.domain == domain
            for bound in s.definitions
            if self.index.contains(domain, bound, d) is Answer.YES
        ]
        if not candidates:
            return None
        bound = {b for _, b in candidates}
        innermost = {
            b for b in bound if all(self.index.contains(domain, o, b) is Answer.YES for o in bound)
        } or bound
        winners = [s for s, b in candidates if b in innermost]
        return frozenset(s.element for s in winners), frozenset(s.binding for s in winners)

    def _glob_owners(self, path: str) -> _Owners | None:
        """Rule 3: among the globs that match, the most specific wins."""
        matching = [g for g in self.globs if path in g.files]
        if not matching:
            return None
        best = max(specificity(g.glob) for g in matching)
        winners = [g for g in matching if specificity(g.glob) == best]
        return frozenset(g.element for g in winners), frozenset(g.binding for g in winners)

    def _note_tie(self, owners: _Owners, example: str) -> None:
        elements, bindings = owners
        if len(elements) > 1:
            self.ties.setdefault(elements, (set(), example))[0].update(bindings)

    def _report_ties(self) -> None:
        for elements, (bindings, example) in sorted(self.ties.items(), key=lambda t: sorted(t[0])):
            first, *others = sorted(elements)
            self.findings.append(
                Finding(
                    "D8",
                    Severity.WARNING,
                    f"ties with {', '.join(others)} for {example}, which then has no single "
                    f"owner (ADR 0004): {', '.join(sorted(bindings))}",
                    self._where(self.project.model.elements[first]),
                )
            )

    # ---- D4

    def _uncovered(self, owned: set[tuple[str, str]]) -> None:
        excluded = [glob_regex(g) for g in self.project.config.unmapped_exclude]
        for domain, index in sorted(self.index.indexes.items()):
            for path in self.index.files.get(domain, ()):
                if any(p.fullmatch(path) for p in excluded):
                    continue
                definitions = index.definitions.get(path, ())
                roots = {d.symbol for d in definitions if d.parent is None}
                # An owned file owns what is in it, so only its top level needs looking at.
                top = [
                    d for d in definitions if d.parent in roots and (domain, _key(d)) not in owned
                ]
                if not top:
                    continue
                count = sum(1 for d in definitions if d.parent in roots)
                shown = ", ".join(d.symbol.rsplit(":", 1)[-1] for d in top[:5])
                more = f" and {len(top) - 5} more" if len(top) > 5 else ""
                self.findings.append(
                    Finding(
                        "D4",
                        Severity.INFO,
                        f"no element binds {shown}{more}: {len(top)} of the {count} top-level "
                        "definitions here",
                        Location(self._display(path), top[0].range.start.line),
                    )
                )

    def _display(self, path: str) -> Path:
        """A project file's path as findings give it: relative to `pernocta/`."""
        return Path(os.path.relpath(self.index.root / path, self.pernocta_dir))


def _key(d: Definition) -> str:
    return f"{d.file}\0{d.symbol}"
