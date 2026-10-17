"""Model records (record-format §3).

Records are immutable values. An absent field holds its default, which for every set,
interval and type field is ⊤ (ADR 0008). Bound values inside intervals are kept as text
here; parsing them into domains is the job of the type layer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from pernocta.vocabulary import UNIT, UNKNOWN, ConnectionKind, IsolationKind

Basis = Literal["open", "external"]
Phase = Literal["build", "load", "run"]
Compatibility = Literal["exact", "semver", "range"]
Direction = Literal["produces", "consumes"]
# What a pack's code implements for a domain (ADR 0014 §4).
Capability = Literal["set", "version_scheme", "type_source", "binding"]
CAPABILITIES: tuple[Capability, ...] = ("set", "version_scheme", "type_source", "binding")

ALL_PHASES: frozenset[Phase] = frozenset({"build", "load", "run"})


@dataclass(frozen=True, slots=True)
class Interval:
    """A model-level set `[must, may]`. `None` means ⊥ for `must` and ⊤ for `may`."""

    must: str | None = None
    may: str | None = None
    basis: Basis | None = None

    @classmethod
    def exactly(cls, value: str, basis: Basis | None = None) -> Interval:
        return cls(must=value, may=value, basis=basis)

    @property
    def exact(self) -> str | None:
        """The single value when both bounds are equal, otherwise None."""
        return self.must if self.must is not None and self.must == self.may else None

    @property
    def is_top(self) -> bool:
        """No bounds and no basis: "anything", the default for absent fields."""
        return self.must is None and self.may is None and self.basis is None


TOP = Interval()

AttrValue = str | int | float | bool | Interval


@dataclass(frozen=True, slots=True)
class Element:
    id: str
    name: str
    kind: str = UNIT
    parent: str | None = None
    language: str | None = None
    language_version: Interval = TOP
    version: Interval = TOP
    phases: frozenset[Phase] = frozenset()  # empty means all phases
    binds: frozenset[str] = frozenset()
    satisfies: frozenset[str] = frozenset()
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Port:
    """One-way and single-typed (ADR 0013)."""

    id: str
    element: str
    name: str
    direction: Direction
    kind: ConnectionKind = UNKNOWN
    protocol: Interval = TOP
    role: Interval = TOP
    type: Interval = TOP
    # Producing ports of leaves: the inputs that may affect this output, and UNMODELLED.
    # None (absent) means every input plus UNMODELLED; an empty set means "constant".
    affected_by: frozenset[str] | None = None
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Connection:
    """From a producing port to a consuming port."""

    id: str
    from_port: str
    to_port: str
    kind: ConnectionKind = UNKNOWN
    protocol: Interval = TOP
    phase: Phase | None = None
    carries: Mapping[str, Interval] = field(default_factory=dict[str, Interval])
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Position:
    element: str
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class View:
    id: str
    name: str
    elements: frozenset[str] = frozenset()
    positions: frozenset[Position] = frozenset()


@dataclass(frozen=True, slots=True)
class Message:
    name: str
    from_role: str
    to_role: str
    sync: bool
    type: str
    kind: ConnectionKind = UNKNOWN


@dataclass(frozen=True, slots=True)
class Protocol:
    name: str
    roles: frozenset[str]
    messages: tuple[Message, ...]
    refines: str | None = None
    over: str | None = None
    version_scheme: str | None = None
    compatibility: Compatibility | None = None
    sequence: str | None = None


@dataclass(frozen=True, slots=True)
class AttrDecl:
    """An attribute a kind gives meaning to: its type, and optionally a default value."""

    type: str
    default: AttrValue | None = None


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    refines: str
    icon: str | None = None  # an SVG file, relative to the owner's root
    description: str | None = None
    attrs: Mapping[str, AttrDecl] = field(default_factory=dict[str, AttrDecl])


@dataclass(frozen=True, slots=True)
class TypeDef:
    """A named type: abstract (`refines`) or an alias (`definition`)."""

    name: str
    refines: str | None = None
    definition: str | None = None


@dataclass(frozen=True, slots=True)
class Isolation:
    """No path from `from_ref` to `to_ref` in the trigger or data graph (ADR 0013 §5).

    `trigger`: from does not cause to. `data`: to is independent of from. Each end is an
    element (with its descendants) or a port.
    """

    id: str
    from_ref: str
    to_ref: str
    kind: IsolationKind
    satisfies: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class DomainDef:
    """A domain a pack declares, with what its code implements for it (packs only)."""

    name: str
    capabilities: frozenset[Capability]
    description: str | None = None


Record = Element | Port | Connection | View | Protocol | Kind | TypeDef | Isolation | DomainDef
