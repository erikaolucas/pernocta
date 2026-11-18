"""Which element owns a piece of code (ADR 0004): at most one, through its bindings.

A symbol binding beats a path binding, the innermost bound definition wins among symbol
bindings, and the most specific glob among path bindings. What stays tied has several
owners, which D8 reports.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from pernocta.code.bindings import Definition
from pernocta.code.index import CodeIndex, specificity
from pernocta.sets.logic import Answer


@dataclass(frozen=True)
class SymbolBinding:
    element: str
    binding: str
    domain: str
    definitions: tuple[Definition, ...]


@dataclass(frozen=True)
class GlobBinding:
    element: str
    binding: str
    glob: str
    files: frozenset[str]


@dataclass(frozen=True)
class Owners:
    elements: frozenset[str]
    bindings: frozenset[str]  # the bindings that won

    @property
    def single(self) -> str | None:
        """The one owner, or None for a tie."""
        return next(iter(self.elements)) if len(self.elements) == 1 else None


@dataclass
class Ownership:
    """The bindings that name code, and who owns what they name."""

    index: CodeIndex
    symbols: Sequence[SymbolBinding]
    globs: Sequence[GlobBinding]
    _memo: dict[tuple[str, Definition], Owners | None] = field(
        default_factory=dict[tuple[str, Definition], Owners | None]
    )

    @property
    def bound(self) -> frozenset[str]:
        """The elements with a binding that names code."""
        return frozenset(s.element for s in self.symbols) | {g.element for g in self.globs}

    def of(self, domain: str, definition: Definition) -> Owners | None:
        """Who owns a definition: its symbol owners, or else its file's."""
        key = (domain, definition)
        if key not in self._memo:
            self._memo[key] = self._symbol_owners(domain, definition) or self.of_file(
                definition.file
            )
        return self._memo[key]

    def _symbol_owners(self, domain: str, d: Definition) -> Owners | None:
        """Rule 2: among the bound definitions that contain `d`, the innermost wins."""
        index = self.index
        candidates = [
            (s, bound)
            for s in self.symbols
            if s.domain == domain
            for bound in s.definitions
            if index.contains(domain, bound, d) is Answer.YES
        ]
        if not candidates:
            return None
        bound = {b for _, b in candidates}
        innermost = {
            b for b in bound if all(index.contains(domain, o, b) is Answer.YES for o in bound)
        } or bound
        winners = [s for s, b in candidates if b in innermost]
        return Owners(frozenset(s.element for s in winners), frozenset(s.binding for s in winners))

    def of_file(self, path: str) -> Owners | None:
        """Rule 3: among the globs that match, the most specific wins."""
        matching = [g for g in self.globs if path in g.files]
        if not matching:
            return None
        best = max(specificity(g.glob) for g in matching)
        winners = [g for g in matching if specificity(g.glob) == best]
        return Owners(frozenset(g.element for g in winners), frozenset(g.binding for g in winners))
