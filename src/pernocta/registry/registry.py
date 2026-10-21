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
from pernocta.model.records import DomainDef, Kind, Protocol, TypeDef
from pernocta.sets.domain import Domain, DomainFailure
from pernocta.sets.logic import NO, YES, Answer, Verdict
from pernocta.store.problems import Location
from pernocta.types.environment import NamedType, named_from_type_def
from pernocta.vocabulary import UNIT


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

    def has_kind(self, name: str) -> bool:
        return name == UNIT or name in self.kinds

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

    def is_kind(self, kind: str, ancestor: str) -> Verdict:
        """Whether `kind` is `ancestor` or refines it, transitively. Every kind is a `unit`."""
        if ancestor == UNIT or kind == ancestor:
            return YES
        seen = {kind}
        current = kind
        while current != UNIT:
            entry = self.kinds.get(current)
            if entry is None:
                return Verdict.unknown(f"kind {current!r} is not known")
            current = entry.record.refines
            if current == ancestor:
                return YES
            if current in seen:
                return Verdict.unknown(f"kind {current!r} refines itself")
            seen.add(current)
        return NO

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
