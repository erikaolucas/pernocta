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

from pernocta.model.names import owner_of, split_version
from pernocta.model.records import AttrDecl, AttrValue, DomainDef, Kind, Protocol, TypeDef
from pernocta.sets.domain import Domain, DomainFailure
from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import NO, YES, Answer, Verdict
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
class Entry[R]:
    record: R
    origin: Origin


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
    protocols: Mapping[str, Entry[Protocol]]
    types: Mapping[str, Entry[TypeDef]]
    domains: Mapping[str, Entry[DomainDef]]
    roots: Mapping[str, Path]  # owner → the directory its paths resolve against
    # Owners whose names can't be known: packs that are listed or required but unavailable.
    unavailable: frozenset[str] = frozenset()
    # Domain name → its implementation from pack code (guarded, slice 1 step 3g).
    implementations: Mapping[str, Domain[Any]] = field(default_factory=dict[str, Domain[Any]])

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

    def protocol_matches(self, reference: str) -> tuple[str, ...]:
        """Protocols a reference may name: the exact versioned name, or else the versions of
        its base name that its range may admit. A version is ruled out only when the
        protocol's version scheme is implemented and says so; otherwise it stays possible."""
        if reference in self.protocols:
            return (reference,)
        base, wanted = split_version(reference)
        candidates = [name for name in sorted(self.protocols) if split_version(name)[0] == base]
        if wanted is None:
            return tuple(candidates)
        return tuple(name for name in candidates if not self._version_outside(name, wanted))

    def _version_outside(self, protocol: str, wanted: str) -> bool:
        version = split_version(protocol)[1]
        scheme = self.protocols[protocol].record.version_scheme
        domain = self.implementations.get(scheme) if scheme else None
        if version is None or domain is None:
            return False
        try:
            return domain.leq(domain.parse(version), domain.parse(wanted)) is Answer.NO
        except (ValueError, DomainFailure):
            return False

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

    def is_protocol(self, protocol: str, ancestor: str) -> Verdict:
        """Whether a protocol refines another, transitively. Both are protocol references."""
        if protocol == ancestor:
            return YES
        seen: set[str] = set()
        current = protocol
        while True:
            match self.protocol_matches(current):
                case ():
                    return Verdict.unknown(f"protocol {current!r} is not known")
                case (name,):
                    pass
                case _:
                    return Verdict.unknown(f"which version of {current!r} is meant isn't decided")
            if name in seen:
                return Verdict.unknown(f"protocol {name!r} refines itself")
            seen.add(name)
            parent = self.protocols[name].record.refines
            if parent is None:
                return NO
            if parent == ancestor or self.protocol_matches(parent) == (ancestor,):
                return YES
            current = parent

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
