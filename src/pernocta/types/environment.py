"""What the type engine needs to know: named types and domains.

Plugins provide most of both (step 3, the plugin host). Projects add their own named types
in `types.toml`. `StaticEnvironment` is the plain implementation, built from mappings.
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


@dataclass(frozen=True, slots=True)
class NamedType:
    """An abstract type (`refines`, no definition) or an alias (`definition`)."""

    name: str
    refines: tuple[str, ...] = ()
    definition: TypeExpr | None = None


class Environment(Protocol):
    @property
    def root(self) -> Path:
        """The project root, against which type-source paths resolve."""
        ...

    def named(self, name: str) -> NamedType | None: ...

    def names(self) -> Iterable[str]: ...

    def domain(self, domain_id: str) -> Domain[Any] | None: ...


@dataclass(frozen=True)
class StaticEnvironment:
    types: Mapping[str, NamedType] = field(default_factory=dict[str, NamedType])
    domains: Mapping[str, Domain[Any]] = field(default_factory=dict[str, Domain[Any]])
    root: Path = Path()

    def named(self, name: str) -> NamedType | None:
        return self.types.get(name)

    def names(self) -> Iterable[str]:
        return self.types.keys()

    def domain(self, domain_id: str) -> Domain[Any] | None:
        return self.domains.get(domain_id)

    def with_types(self, *types: NamedType) -> StaticEnvironment:
        return StaticEnvironment(
            {**self.types, **{t.name: t for t in types}}, self.domains, self.root
        )


def named_from_type_def(record: TypeDef) -> NamedType:
    """A project `types.toml` record as a named type. Raises TypeSyntaxError for bad definitions."""
    if record.definition is not None:
        return NamedType(record.name, definition=parse_type(record.definition))
    return NamedType(record.name, refines=(record.refines,) if record.refines else ())
