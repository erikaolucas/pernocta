"""What the type engine needs to know: named types and domains.

Packs provide most of both (ADR 0014; assembled into a registry in step 3e). Projects add
their own named types in `types.toml`. `StaticEnvironment` is the plain implementation,
built from mappings.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pernocta.model.records import TypeDef
from pernocta.sets.domain import Domain
from pernocta.types.ast import TypeExpr
from pernocta.types.parser import parse_type
from pernocta.vocabulary import ANY_TYPE, PROJECT


@dataclass(frozen=True, slots=True)
class NamedType:
    """An abstract type (`refines`, no definition) or an alias (`definition`)."""

    name: str
    refines: tuple[str, ...] = ()
    definition: TypeExpr | None = None


class Environment(Protocol):
    def root_of(self, owner: str) -> Path:
        """The root of a project (`custom`) or pack, against which its type-source paths resolve."""
        ...

    def named(self, name: str) -> NamedType | None: ...

    def names(self) -> Iterable[str]: ...

    def domain(self, domain_id: str) -> Domain[Any] | None: ...


@dataclass(frozen=True)
class StaticEnvironment:
    types: Mapping[str, NamedType] = field(default_factory=dict[str, NamedType])
    domains: Mapping[str, Domain[Any]] = field(default_factory=dict[str, Domain[Any]])
    root: Path = Path()  # the project root
    pack_roots: Mapping[str, Path] = field(default_factory=dict[str, Path])

    def root_of(self, owner: str) -> Path:
        return self.pack_roots.get(owner, self.root)

    def named(self, name: str) -> NamedType | None:
        return self.types.get(name)

    def names(self) -> Iterable[str]:
        return self.types.keys()

    def domain(self, domain_id: str) -> Domain[Any] | None:
        return self.domains.get(domain_id)

    def with_types(self, *types: NamedType) -> StaticEnvironment:
        return StaticEnvironment(
            {**self.types, **{t.name: t for t in types}}, self.domains, self.root, self.pack_roots
        )


def named_from_type_def(record: TypeDef, owner: str = PROJECT) -> NamedType:
    """A `types.toml` record as a named type. Raises TypeSyntaxError for bad definitions."""
    if record.definition is not None:
        return NamedType(record.name, definition=parse_type(record.definition, owner))
    # `any` is the top of every hierarchy, so refining it is the same as refining nothing.
    roots = (None, ANY_TYPE)
    return NamedType(record.name, refines=() if record.refines in roots else (record.refines,))
