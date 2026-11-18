"""The edges capability, as pack code implements it (pack-api.md §10, ADR 0030 §2).

A language pack's edge scheme lists the imports in each file the project's `[pack.<id>]
include` takes, from syntax alone: from the module or definition that imports, to what it
names. The scheme says what a name could be, as symbols its domain's bindings would write,
most specific first (`pernocta.store:files`, then `pernocta.store.files`); the core takes
the first one the binding scheme resolves in the project. A target none of them resolves
to is outside the project: a library, the standard library, a runtime's module.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from pernocta.code.bindings import SourceFile
from pernocta.code.syntax import Range
from pernocta.model.records import Phase


@dataclass(frozen=True, slots=True)
class Import:
    """One import a file makes."""

    source: str  # the symbol of the module or definition that imports, as a binding writes it
    targets: tuple[str, ...]  # what it may name, as symbols, most specific first
    specifier: str  # as written: `pernocta.store`, `./scene`, `react`
    range: Range  # the import's place in the file
    phase: Phase = "load"  # `load`: as the module loads; `run`: later; `build`: types only


class EdgeScheme(ABC):
    """What a language pack implements for a domain with the `edges` capability."""

    id: str

    @abstractmethod
    def imports(self, file: SourceFile) -> Sequence[Import]:
        """The imports in one file, in the order they are written. Raise LookupError if the
        file can't be read at all (its imports are unknown). A file with syntax errors gives
        the imports that could be read. The binding scheme of the same domain checks the
        settings the file comes with."""
