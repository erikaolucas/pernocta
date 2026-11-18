"""Lifting (ADR 0030 §4): the code's imports, between the elements that own the code.

An import runs between two places, each an element and a file: where it is written (the
owner of the module or definition it is written in) and what it names (the owner of the
definition its target resolves to). Imports of something outside the project, and from or
to code no single element owns, aren't lifted: D4 and D8 say why. An import between two
elements is a lifted edge, and the lifted edges are the extracted `requires` graph,
derived and never written. Imports inside one element are kept too, since a path through
an element runs along them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pernocta.code.bindings import Definition
from pernocta.code.edges import Import
from pernocta.code.index import CodeIndex
from pernocta.code.ownership import Ownership


@dataclass(frozen=True, order=True)
class Place:
    element: str
    file: str  # relative to the project root, with `/`


@dataclass(frozen=True)
class Lifted:
    """One import between code the project's elements own."""

    source: Place
    target: Place
    found: Import
    symbol: str  # what it names, as its domain's bindings write it
    domain: str


@dataclass(frozen=True)
class Extracted:
    imports: tuple[Lifted, ...]  # by domain and file, in the order they are written
    read: frozenset[str]  # the elements owning code whose imports were read
    unknown: Mapping[str, tuple[str, ...]]  # element → its files whose imports are unknown

    def edges(self) -> dict[tuple[str, str], tuple[Lifted, ...]]:
        """The lifted edges: imports between two elements, by (source, target)."""
        found: dict[tuple[str, str], list[Lifted]] = {}
        for lifted in self.imports:
            if lifted.source.element != lifted.target.element:
                key = (lifted.source.element, lifted.target.element)
                found.setdefault(key, []).append(lifted)
        return {key: tuple(imports) for key, imports in sorted(found.items())}


def lift(index: CodeIndex, ownership: Ownership) -> Extracted:
    imports: list[Lifted] = []
    read: set[str] = set()
    unknown: dict[str, set[str]] = {}
    for domain, found in sorted(index.imports.items()):
        definitions = index.indexes[domain].definitions
        for file in sorted(found.unknown):
            for element in _owners(domain, file, definitions.get(file, ()), ownership):
                unknown.setdefault(element, set()).add(file)
        for file, written in sorted(found.imports.items()):
            here = definitions.get(file, ())
            read.update(_owners(domain, file, here, ownership))
            for one in written:
                source = _source(domain, file, here, one.source, ownership)
                named = index.named(domain, one)
                if source is None or named is None:
                    continue
                symbol, definition = named
                owners = ownership.of(domain, definition)
                target = None if owners is None else owners.single
                if target is not None:
                    place = Place(target, definition.file)
                    imports.append(Lifted(Place(source, file), place, one, symbol, domain))
    return Extracted(
        tuple(imports),
        frozenset(read),
        {element: tuple(sorted(files)) for element, files in sorted(unknown.items())},
    )


def _owners(
    domain: str, file: str, definitions: tuple[Definition, ...], ownership: Ownership
) -> set[str]:
    """The elements owning some of a file."""
    found = {o.single for d in definitions if (o := ownership.of(domain, d)) is not None}
    if not definitions and (whole := ownership.of_file(file)) is not None:
        found.add(whole.single)
    return {e for e in found if e is not None}


def _source(
    domain: str,
    file: str,
    definitions: tuple[Definition, ...],
    symbol: str,
    ownership: Ownership,
) -> str | None:
    """The one owner of the module or definition an import is written in."""
    written = next((d for d in definitions if d.symbol == symbol), None)
    written = written or next((d for d in definitions if d.parent is None), None)
    owners = ownership.of_file(file) if written is None else ownership.of(domain, written)
    return None if owners is None else owners.single
