"""The binding capability, as pack code implements it (pack-api.md §9, ADR 0020 §2).

A language pack's binding scheme lists the definitions in each file the project's
`[pack.<id>] include` takes. From those the core builds an index, and asks the scheme
whether a symbol names anything (`resolve`) and whether one definition lies inside another
(`contains`). Both have defaults built on the index and on ranges, which a scheme may
override where its language knows better.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pernocta.code.syntax import Range
from pernocta.sets.logic import Answer


@dataclass(frozen=True, slots=True)
class SourceFile:
    """One file a binding scheme reads."""

    path: str  # relative to the project root, with `/`
    source: bytes
    settings: Mapping[str, Any]  # the project's `[pack.<id>]` table


@dataclass(frozen=True, slots=True)
class Definition:
    """A piece of code a binding can name."""

    symbol: str  # the canonical name, as written after `<domain>:` in a binding
    kind: str  # the scheme's own word: module, class, function, …
    file: str  # relative to the project root, with `/`
    range: Range  # the whole definition
    name_range: Range  # its name, where an editor jumps to
    parent: str | None = None  # the symbol of the definition it lies in


@dataclass(frozen=True, slots=True)
class Partial:
    """Definitions of a file that the scheme couldn't read completely (a syntax error, a
    file outside what it understands): what is missing from it is unknown."""

    definitions: Sequence[Definition]
    reason: str


@dataclass(frozen=True)
class DefinitionIndex:
    """Every definition the scheme listed, and the files it couldn't read completely."""

    definitions: Mapping[str, tuple[Definition, ...]]  # by file
    incomplete: Mapping[str, str] = field(default_factory=dict[str, str])  # file → reason

    def by_symbol(self, symbol: str) -> tuple[Definition, ...]:
        return tuple(
            d
            for file in sorted(self.definitions)
            for d in self.definitions[file]
            if d.symbol == symbol
        )


@dataclass(frozen=True, slots=True)
class Resolution:
    """What a symbol names: YES with its definitions, NO, or UNKNOWN with a reason."""

    answer: Answer
    definitions: tuple[Definition, ...] = ()
    reason: str | None = None


class BindingScheme(ABC):
    """What a language pack implements for a domain with the `binding` capability."""

    id: str

    def settings_problems(self, settings: Mapping[str, Any]) -> list[str]:
        """What is wrong with the project's `[pack.<id>]` table, besides `include`, which
        the core reads. Each problem is finding K16."""
        del settings
        return []

    @abstractmethod
    def definitions(self, file: SourceFile) -> Sequence[Definition] | Partial:
        """The definitions in one file, each with `file` set to `file.path`. Raise
        LookupError if the file can't be read at all (its definitions are unknown)."""

    def resolve(self, symbol: str, index: DefinitionIndex) -> Resolution:
        """The definitions `symbol` names. By default, those with exactly that symbol;
        none is NO, or UNKNOWN while some file couldn't be read completely."""
        found = index.by_symbol(symbol)
        if found:
            return Resolution(Answer.YES, found)
        if index.incomplete:
            files = ", ".join(sorted(index.incomplete))
            return Resolution(Answer.UNKNOWN, reason=f"not every file could be read: {files}")
        return Resolution(Answer.NO)

    def contains(self, outer: Definition, inner: Definition) -> Answer:
        """Whether `inner` lies inside `outer`. By default, by their ranges in one file."""
        return Answer.of(outer.file == inner.file and outer.range.contains(inner.range))
