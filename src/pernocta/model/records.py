"""Model records (record-format §3).

Records are immutable values. An absent field holds its default, which for every set,
interval and type field is ⊤ (ADR 0008). Bound values inside intervals are kept as text
here; parsing them into domains is the job of the type layer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

Basis = Literal["open", "external"]
Phase = Literal["build", "load", "run"]
Compatibility = Literal["exact", "semver", "range"]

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
    kind: str = "unit"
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
    id: str
    element: str
    name: str
    protocol: Interval = TOP
    role: Interval = TOP
    sends: Interval = TOP
    accepts: Interval = TOP
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Connection:
    id: str
    from_port: str
    to_port: str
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


@dataclass(frozen=True, slots=True)
class Protocol:
    name: str
    refines: str
    roles: frozenset[str]
    messages: tuple[Message, ...]
    over: str | None = None
    version_scheme: str | None = None
    compatibility: Compatibility | None = None
    sequence: str | None = None


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    refines: str


@dataclass(frozen=True, slots=True)
class TypeDef:
    """A project-local named type: abstract (`refines`) or an alias (`definition`)."""

    name: str
    refines: str | None = None
    definition: str | None = None


Record = Element | Port | Connection | View | Protocol | Kind | TypeDef
