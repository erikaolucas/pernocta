"""Model records (record-format §3).

Records are immutable values. An absent field holds its default, which for every set,
interval and type field is ⊤ (ADR 0008). Bound values inside intervals are kept as text
here; parsing them into domains is the job of the type layer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from pernocta.vocabulary import KindSort

Basis = Literal["open", "external"]
Phase = Literal["build", "load", "run"]
Direction = Literal["produces", "consumes"]
Shape = Literal["no_path", "no_cycle"]  # invariants (ADR 0015 §6)
# An element's stage (ADR 0019), in order.
LifecycleStatus = Literal[
    "proposed",
    "planning",
    "requirements_analysis",
    "design",
    "implementation",
    "testing",
    "deployment",
    "maintenance",
    "deprecated",
    "decommissioned",
]
LIFECYCLE: tuple[LifecycleStatus, ...] = (
    "proposed",
    "planning",
    "requirements_analysis",
    "design",
    "implementation",
    "testing",
    "deployment",
    "maintenance",
    "deprecated",
    "decommissioned",
)
SHAPES: tuple[Shape, ...] = ("no_path", "no_cycle")
# What a pack's code implements for a domain (ADR 0014 §4).
Capability = Literal["set", "version_scheme", "type_source", "binding", "edges"]
CAPABILITIES: tuple[Capability, ...] = ("set", "version_scheme", "type_source", "binding", "edges")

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


@dataclass(frozen=True, slots=True)
class NameSet:
    """An interval of sets of names (ADR 0015 §2): the kinds a thing definitely has (`must`)
    and may have (`may`). `may = None` is ⊤: any names, including ones defined later."""

    must: frozenset[str] = frozenset()
    may: frozenset[str] | None = None
    basis: Basis | None = None

    @classmethod
    def exactly(cls, *names: str, basis: Basis | None = None) -> NameSet:
        return cls(frozenset(names), frozenset(names), basis)

    @property
    def exact(self) -> frozenset[str] | None:
        """The one set, when both bounds are equal, otherwise None."""
        return self.must if self.may == self.must else None

    @property
    def is_top(self) -> bool:
        """Nothing known: the default for absent kinds."""
        return not self.must and self.may is None and self.basis is None


ANY_NAMES = NameSet()


@dataclass(frozen=True, slots=True)
class TemplateEntry:
    """What a record is an image of (ADR 0017 §2, ADR 0026 §2).

    `of` is the template record, as `<owner>:<ID>`: a pack's ID, or `custom` for the
    project's templates. `instance` is the instance record (`T-`) the image belongs to.
    """

    of: str
    instance: str


@dataclass(frozen=True, slots=True)
class Instance:
    """One use of a template (ADR 0026 §2): the records whose `templates` entries name it
    are its images. `template` is `<owner>:<name>`, a pack's or the project's (`custom`)."""

    id: str
    template: str


AttrValue = str | int | float | bool | Interval


@dataclass(frozen=True, slots=True)
class Element:
    """A thing in the system. Its `kinds` are an interval of element kinds (ADR 0017 §4).
    Containment is a tree (ADR 0026 §1): one `parent`, or None at the top level."""

    id: str
    name: str
    kinds: NameSet = ANY_NAMES  # every element is a `unit`, whatever its kinds say
    parent: str | None = None
    lifecycle_status: LifecycleStatus | None = None  # None: not stated (ADR 0019)
    language: str | None = None
    language_version: Interval = TOP
    version: Interval = TOP
    phases: frozenset[Phase] = frozenset()  # empty means all phases
    binds: frozenset[str] = frozenset()
    satisfies: frozenset[str] = frozenset()
    templates: frozenset[TemplateEntry] = frozenset()
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Port:
    """One-way and single-typed (ADR 0013), with a set of connection kinds (ADR 0015)."""

    id: str
    element: str
    name: str
    direction: Direction
    kinds: NameSet = ANY_NAMES
    type: Interval = TOP
    templates: frozenset[TemplateEntry] = frozenset()
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)
    # Producing ports: per connection kind, the inputs that may affect this output along
    # that kind, and UNMODELLED. A kind not listed means every input plus UNMODELLED; an
    # empty list means none (ADR 0015 §5).
    affected_by: Mapping[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class Connection:
    """From a producing port to a consuming port, with its own kinds and payload type
    (ADR 0016)."""

    id: str
    from_port: str
    to_port: str
    kinds: NameSet = ANY_NAMES
    type: Interval = TOP
    phase: Phase | None = None
    templates: frozenset[TemplateEntry] = frozenset()
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)
    attrs: Mapping[str, AttrValue] = field(default_factory=dict[str, AttrValue])


@dataclass(frozen=True, slots=True)
class View:
    """What a view draws (ADR 0021 §1). Exporters draw it (ADR 0027)."""

    id: str
    name: str
    of: str | None = None  # the element the view is of
    primary: bool = False  # the view entering `of` opens
    depth: int = 0  # levels below `of` (or the top of the model) drawn
    elements: frozenset[str] = frozenset()  # drawn besides what `depth` draws
    expanded: frozenset[str] = frozenset()  # drawn elements whose children are drawn too
    hidden: frozenset[str] = frozenset()  # not drawn, with what is below them
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)


@dataclass(frozen=True, slots=True)
class AttrDecl:
    """An attribute a kind gives meaning to: its type, and optionally a default value."""

    type: str
    default: AttrValue | None = None


@dataclass(frozen=True, slots=True)
class Kind:
    """An element or connection kind: a name in a hierarchy (ADR 0015 §1)."""

    name: str
    applies_to: frozenset[KindSort] = frozenset()  # empty means both sorts
    refines: frozenset[str] = frozenset()
    includes: frozenset[str] = frozenset()  # kinds that are this kind, listed from here
    icon: str | None = None  # an SVG file, relative to the owner's root
    description: str | None = None
    attrs: Mapping[str, AttrDecl] = field(default_factory=dict[str, AttrDecl])

    @property
    def sorts(self) -> frozenset[KindSort]:
        return self.applies_to or frozenset({"element", "connection"})


@dataclass(frozen=True, slots=True)
class TypeDef:
    """A named type: abstract (`refines`) or an alias (`definition`)."""

    name: str
    refines: frozenset[str] = frozenset()  # for an abstract type
    definition: str | None = None  # for an alias
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)


@dataclass(frozen=True, slots=True)
class Invariant:
    """A property of paths in one connection kind's graph (ADR 0015 §6).

    `no_path`: no path from anything in `from_refs` to anything in `to_refs`. `no_cycle`: no
    path among `within` returns to where it started. Paths through `unless_through` are
    allowed. Each reference is an element (with its descendants), a port, or
    `kind:<element kind>`, every element whose kinds definitely include that kind (ADR 0034
    §3).
    """

    id: str
    kind: str
    shape: Shape
    from_refs: frozenset[str] = frozenset()
    to_refs: frozenset[str] = frozenset()
    within: frozenset[str] = frozenset()
    unless_through: frozenset[str] = frozenset()
    satisfies: frozenset[str] = frozenset()
    templates: frozenset[TemplateEntry] = frozenset()
    description: str | None = None  # prose, for readers; nothing checks it (ADR 0033)


@dataclass(frozen=True, slots=True)
class DomainDef:
    """A domain a pack declares, with what its code implements for it (packs only)."""

    name: str
    capabilities: frozenset[Capability]
    grammars: frozenset[str] = frozenset()  # the Tree-sitter grammars its code reads (ADR 0020 §1)
    description: str | None = None


Record = Element | Port | Connection | Instance | View | Kind | TypeDef | Invariant | DomainDef
