"""Choosing pack versions: the newest that satisfy every range (ADR 0014 §6).

resolvelib, the resolver pip uses, does the search, so a set of ranges that some choice of
installed versions satisfies is never reported as a conflict. A pack that isn't installed
at all is left out: the registry reports it (K2). One that is installed, but whose ranges
no installed version satisfies, is K8, and the rest is resolved without it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from resolvelib import AbstractProvider, BaseReporter, Resolver
from resolvelib.resolvers import RequirementInformation, ResolutionImpossible

from pernocta.registry.directory import Installed, PackIndex
from pernocta.semver import Range
from pernocta.store.problems import Finding, Location, Severity

CONFIG = Path("pernocta.toml")


@dataclass(frozen=True, slots=True)
class Requirement:
    """A range on one pack, and who asks for it."""

    id: str
    range: Range
    source: str  # "`[packs]`" or "pack <id> <version>"
    location: Location


def project_requirements(packs: Mapping[str, str]) -> list[Requirement]:
    """The project's `[packs]`, as requirements."""
    return [
        Requirement(
            pack_id, Range.parse(text), "`[packs]`", Location(file=CONFIG, field=f"packs.{pack_id}")
        )
        for pack_id, text in sorted(packs.items())
    ]


def pack_requirements(pack: Installed) -> list[Requirement]:
    """What a pack's manifest `requires`."""
    return [
        Requirement(
            pack_id,
            Range.parse(text),
            f"pack {pack.id} {pack.manifest.version}",
            Location(file=pack.display / "pack.toml", field=f"requires.{pack_id}"),
        )
        for pack_id, text in sorted(pack.manifest.requires.items())
    ]


@dataclass(frozen=True)
class Resolution:
    chosen: Mapping[str, Installed]
    findings: tuple[Finding, ...] = ()
    unresolved: frozenset[str] = field(default_factory=frozenset[str])  # reported as K8


class _Provider(AbstractProvider[Requirement, Installed, str]):
    def __init__(self, index: PackIndex, excluded: set[str]) -> None:
        self.index = index
        self.excluded = excluded

    def identify(self, requirement_or_candidate: Requirement | Installed) -> str:
        return requirement_or_candidate.id

    def get_preference(
        self,
        identifier: str,
        resolutions: Mapping[str, Installed],
        candidates: Mapping[str, Iterator[Installed]],
        information: Mapping[str, Iterator[RequirementInformation[Requirement, Installed]]],
        backtrack_causes: Sequence[RequirementInformation[Requirement, Installed]],
    ) -> str:
        return identifier  # deterministic: by pack ID

    def find_matches(
        self,
        identifier: str,
        requirements: Mapping[str, Iterator[Requirement]],
        incompatibilities: Mapping[str, Iterator[Installed]],
    ) -> list[Installed]:
        ranges = [requirement.range for requirement in requirements[identifier]]
        bad = {candidate.manifest.version for candidate in incompatibilities[identifier]}
        return [
            candidate
            for candidate in self.index.versions(identifier)  # newest first
            if candidate.manifest.version not in bad
            and all(r.admits(candidate.version) for r in ranges)
        ]

    def is_satisfied_by(self, requirement: Requirement, candidate: Installed) -> bool:
        return requirement.range.admits(candidate.version)

    def get_dependencies(self, candidate: Installed) -> Iterable[Requirement]:
        return [
            requirement
            for requirement in pack_requirements(candidate)
            if requirement.id in self.index.ids and requirement.id not in self.excluded
        ]


def resolve(requirements: Sequence[Requirement], index: PackIndex) -> Resolution:
    """The newest installed versions that satisfy every requirement, transitively."""
    excluded: set[str] = set()
    findings: list[Finding] = []
    while True:
        roots = [r for r in requirements if r.id in index.ids and r.id not in excluded]
        try:
            result = Resolver(_Provider(index, excluded), BaseReporter()).resolve(roots)
        except ResolutionImpossible as impossible:  # pyright: ignore[reportUnknownVariableType]
            # The exception is generic, and `except` can't name its parameters.
            error = cast("ResolutionImpossible[Requirement, Installed]", impossible)
            causes = list(error.causes)
            conflicted = sorted({cause.requirement.id for cause in causes})
            for pack_id in conflicted:
                findings.append(_conflict(pack_id, causes, index))
            excluded |= set(conflicted)
            continue
        chosen = dict(sorted(result.mapping.items()))
        return Resolution(chosen, tuple(findings), frozenset(excluded))


def _conflict(
    pack_id: str, causes: list[RequirementInformation[Requirement, Installed]], index: PackIndex
) -> Finding:
    mine = [cause.requirement for cause in causes if cause.requirement.id == pack_id]
    asked = sorted({(requirement.source, str(requirement.range)) for requirement in mine})
    location = mine[0].location
    ranges = "; ".join(f"{text} from {source}" for source, text in asked)
    versions = ", ".join(p.manifest.version for p in index.versions(pack_id))
    return Finding(
        "K8",
        Severity.ERROR,
        f"no installed version of {pack_id!r} satisfies every range ({ranges}); installed: "
        f"{versions}. Everything it provides is unknown",
        location,
    )
