"""The assembled registry: every name a project can use, with where it came from.

The registry is read-only. It is also the type engine's `Environment`, and answers
hierarchy questions (is this kind a that kind?) three-valued: a name whose pack isn't
available makes the answer unknown, never no (P14).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from pernocta.model.model import Model
from pernocta.model.names import owner_of
from pernocta.model.records import (
    AttrDecl,
    AttrValue,
    Connection,
    DomainDef,
    Element,
    Invariant,
    Kind,
    Port,
    TypeDef,
)
from pernocta.sets.domain import Domain
from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import Verdict
from pernocta.sets.names import NameSets
from pernocta.store.problems import Location
from pernocta.types.environment import NamedType, named_from_type_def
from pernocta.vocabulary import CONNECTION_KINDS, KIND_SORTS, UNIT, KindSort


@dataclass(frozen=True, slots=True)
class Origin:
    """Where a name was defined."""

    owner: str | None  # a pack ID, `custom` for the project, None for the core
    version: str | None  # the pack's version
    location: Location


@dataclass(frozen=True, slots=True)
class Use:
    """Where a name is used: a record's field in the model, a template, a pack's
    definitions, or the project's configuration."""

    location: Location
    owner: str | None  # who uses it: the project (`custom`) or a pack


@dataclass(frozen=True, slots=True)
class Entry[R]:
    record: R
    origin: Origin


type TemplateRecord = Element | Port | Connection | Invariant


@dataclass(frozen=True)
class TemplateContext:
    """One owner's templates (ADR 0017 §1): a pack's `templates/`, or the project's."""

    owner: str  # a pack ID, or `custom`
    model: Model
    locations: Mapping[tuple[str, str], Location]  # (record type, ID) → location

    def locate(self, record_type: str, key: str) -> Location:
        return self.locations.get((record_type, key), Location(record=key))


@dataclass(frozen=True, slots=True)
class InheritedAttr:
    """An attribute a kind has, from its own declaration and its ancestors'."""

    type: str  # every declaration's type must hold: their intersection
    defaults: Mapping[str, AttrValue]  # kind → its default; more than one is a conflict
    declared_by: tuple[str, ...]

    @property
    def default(self) -> AttrValue | None:
        values = set(self.defaults.values())
        return next(iter(values)) if len(values) == 1 else None


@dataclass(frozen=True)
class Registry:
    kinds: Mapping[str, Entry[Kind]]
    types: Mapping[str, Entry[TypeDef]]
    domains: Mapping[str, Entry[DomainDef]]
    roots: Mapping[str, Path]  # owner → the directory its paths resolve against
    # Owners whose names can't be known: packs that are listed or required but unavailable.
    unavailable: frozenset[str] = frozenset()
    # Domain name → its implementation from pack code (guarded, slice 1 step 3g).
    implementations: Mapping[str, Domain[Any]] = field(default_factory=dict[str, Domain[Any]])
    # Owner → its template context, for references `<owner>:<ID>` (ADR 0017 §1).
    templates: Mapping[str, TemplateContext] = field(default_factory=dict[str, TemplateContext])
    # Name → where it is used, in the order the checks found them (api.md §4.3).
    uses: Mapping[str, tuple[Use, ...]] = field(default_factory=dict[str, tuple[Use, ...]])

    # ---- lookups

    def has_kind(self, name: str, sort: KindSort) -> bool:
        """Whether `name` is a kind of this sort: an element kind or a connection kind."""
        if sort == "element" and name == UNIT:
            return True
        if sort == "connection" and name in CONNECTION_KINDS:
            return True
        entry = self.kinds.get(name)
        return entry is not None and sort in entry.record.sorts

    def hierarchy(self, sort: KindSort) -> Hierarchy:
        """The kinds of one sort, through `refines` and `includes` (ADR 0015 §1)."""
        return self._hierarchies[sort]

    @cached_property
    def _hierarchies(self) -> Mapping[KindSort, Hierarchy]:
        built: dict[KindSort, Hierarchy] = {}
        for sort in KIND_SORTS:
            parents: dict[str, set[str]] = {}
            if sort == "connection":
                parents |= {name: set[str]() for name in CONNECTION_KINDS}
            for name, entry in self.kinds.items():
                if sort in entry.record.sorts:
                    parents.setdefault(name, set()).update(entry.record.refines)
            for name, entry in self.kinds.items():
                if sort in entry.record.sorts:
                    for member in entry.record.includes:
                        parents.setdefault(member, set()).add(name)
            # A kind that is only included, from a pack that isn't available, keeps the edge
            # but stays unknown: its own parents can't be known.
            built[sort] = Hierarchy(
                parents,
                top=UNIT if sort == "element" else None,
                known={n for n in parents if self.has_kind(n, sort)},
                what=f"{sort} kind",
            )
        return built

    def template(self, reference: str) -> tuple[TemplateContext, TemplateRecord] | None:
        """The template record `<owner>:<ID>` names, with its context, if it's there."""
        owner, _, key = reference.partition(":")
        context = self.templates.get(owner)
        if context is None:
            return None
        model = context.model
        record = (
            model.elements.get(key)
            or model.ports.get(key)
            or model.connections.get(key)
            or model.invariants.get(key)
        )
        return None if record is None else (context, record)

    def is_unavailable(self, name: str) -> bool:
        return owner_of(name) in self.unavailable

    # ---- hierarchies

    def kind_domain(self, sort: KindSort) -> NameSets:
        """Sets of kinds of one sort, closed upwards (ADR 0015 §2)."""
        return self._kind_domains[sort]

    @cached_property
    def _kind_domains(self) -> Mapping[KindSort, NameSets]:
        return {sort: NameSets(f"{sort} kinds", self.hierarchy(sort)) for sort in KIND_SORTS}

    def kind_ancestors(self, kind: str) -> frozenset[str]:
        """Every kind a kind is, in any of its sorts, itself included."""
        entry = self.kinds.get(kind)
        sorts = entry.record.sorts if entry is not None else frozenset(KIND_SORTS)
        found: set[str] = set()
        for sort in sorts:
            found |= self.hierarchy(sort).ancestors(kind)
        return frozenset(found)

    def attributes(self, kind: str) -> Mapping[str, InheritedAttr]:
        """The `attrs.*` a kind declares or inherits (ADR 0015 §8). An attribute declared by
        several kinds must satisfy all their types; its default is the kind's own, or the
        one default its ancestors agree on."""
        declared: dict[str, list[tuple[str, AttrDecl]]] = {}
        for ancestor in sorted(self.kind_ancestors(kind)):
            entry = self.kinds.get(ancestor)
            attrs: Mapping[str, AttrDecl] = entry.record.attrs if entry else {}
            for key, declaration in attrs.items():
                declared.setdefault(key, []).append((ancestor, declaration))
        own: Mapping[str, AttrDecl] = self.kinds[kind].record.attrs if kind in self.kinds else {}
        result: dict[str, InheritedAttr] = {}
        for key, sources in sorted(declared.items()):
            types = sorted({declaration.type for _, declaration in sources})
            type_text = types[0] if len(types) == 1 else " & ".join(f"({t})" for t in types)
            mine = own.get(key)
            if mine is not None and mine.default is not None:
                defaults: dict[str, AttrValue] = {kind: mine.default}
            else:
                defaults = {k: d.default for k, d in sources if d.default is not None}
            result[key] = InheritedAttr(
                type=type_text,
                defaults=defaults,
                declared_by=tuple(sorted(k for k, _ in sources)),
            )
        return result

    def icon(self, kind: str) -> tuple[str, str] | None:
        """(owner kind, icon path): the kind's own icon, or the one icon its nearest
        ancestors agree on along every path. None when there is none, or several."""
        found = self._icons(kind, frozenset())
        return next(iter(found)) if len(found) == 1 else None

    def _icons(self, kind: str, seen: frozenset[str]) -> frozenset[tuple[str, str]]:
        entry = self.kinds.get(kind)
        if entry is None or kind in seen:
            return frozenset()
        if entry.record.icon is not None:
            return frozenset({(kind, entry.record.icon)})
        found: set[tuple[str, str]] = set()
        for sort in entry.record.sorts:
            for parent in self.hierarchy(sort).parents(kind):
                found |= self._icons(parent, seen | {kind})
        return frozenset(found)

    def is_kind(self, kind: str, ancestor: str, sort: KindSort = "element") -> Verdict:
        """Whether `kind` is `ancestor`, refines it or is included by it, transitively. Every
        element kind is a `unit`."""
        return self.hierarchy(sort).is_a(kind, ancestor)

    # ---- the type engine's Environment

    @cached_property
    def _named(self) -> Mapping[str, NamedType]:
        return {
            name: named_from_type_def(entry.record, entry.origin.owner or "")
            for name, entry in self.types.items()
        }

    def named(self, name: str) -> NamedType | None:
        return self._named.get(name)

    def names(self) -> Iterable[str]:
        return sorted(self.types)

    def domain(self, domain_id: str) -> Domain[Any] | None:
        """The domain's implementation from pack code, if its pack provides one."""
        return self.implementations.get(domain_id)

    def root_of(self, owner: str) -> Path:
        if owner not in self.roots:
            raise LookupError(f"no project or pack {owner!r} to resolve paths against")
        return self.roots[owner]
