"""Which pack versions a project uses: the lock's, when it is up to date (ADR 0014 §6).

| Code | Finding |
|---|---|
| K9 | No lock, or a lock out of date with `pernocta.toml`: versions are resolved afresh (warning) |
| K10 | A locked version that isn't installed (unknown), or whose content has changed (error) |
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pernocta.registry.directory import Installed, PackIndex
from pernocta.registry.lock import LOCK, Locked, tree_hash
from pernocta.registry.resolve import (
    CONFIG,
    Requirement,
    pack_requirements,
    project_requirements,
    resolve,
)
from pernocta.semver import Version
from pernocta.store.problems import Finding, Location, Severity


@dataclass(frozen=True)
class Selection:
    chosen: Mapping[str, Installed]
    findings: tuple[Finding, ...] = ()
    # Packs missing for a reason already reported, so the registry adds no K2 for them.
    explained: frozenset[str] = field(default_factory=frozenset[str])


def select(
    listed: Mapping[str, str],
    index: PackIndex,
    lock: tuple[tuple[Locked, ...], bool] | None,
) -> Selection:
    """Choose versions for a project's `[packs]` from its lock, or by resolving."""
    requirements = project_requirements(listed)
    if lock is None:
        if not listed:
            return Selection({})
        return _fresh(
            requirements,
            index,
            "there is no packs.lock, so pack versions aren't pinned: the newest installed "
            "versions that fit are used",
        )
    entries, canonical = lock
    stale = _stale(entries, requirements, index)
    if stale:
        return _fresh(
            requirements,
            index,
            f"packs.lock is out of date ({'; '.join(stale)}), so the newest installed versions "
            "that fit are used",
        )
    findings: list[Finding] = []
    if not canonical:
        findings.append(
            Finding(
                "S1",
                Severity.INFO,
                "not in canonical form; the next lock rewrites it",
                Location(file=Path(LOCK)),
            )
        )
    chosen: dict[str, Installed] = {}
    explained: set[str] = set()
    for entry in entries:
        where = Location(file=Path(LOCK), record=entry.id)
        installed = index.find(entry.id, entry.version)
        if installed is None:
            explained.add(entry.id)
            findings.append(
                Finding(
                    "K10",
                    Severity.ERROR,
                    f"locked pack {entry.id} {entry.version} is not installed; everything it "
                    "provides is unknown",
                    where,
                )
            )
            continue
        if tree_hash(installed.root) != entry.hash:
            findings.append(
                Finding(
                    "K10",
                    Severity.ERROR,
                    f"installed pack {entry.id} {entry.version} differs from the one locked "
                    "(content hash), so results may differ from the lock's",
                    where,
                )
            )
        chosen[entry.id] = installed
    return Selection(dict(sorted(chosen.items())), tuple(findings), frozenset(explained))


def _fresh(requirements: Sequence[Requirement], index: PackIndex, why: str) -> Selection:
    resolution = resolve(requirements, index)
    warning = Finding("K9", Severity.WARNING, why, Location(file=CONFIG, field="packs"))
    return Selection(
        resolution.chosen, (*resolution.findings, warning), frozenset(resolution.unresolved)
    )


def _stale(
    entries: Sequence[Locked], requirements: Sequence[Requirement], index: PackIndex
) -> list[str]:
    """Why the lock no longer matches what `pernocta.toml` and the packs ask for."""
    locked = {entry.id: entry for entry in entries}
    reasons: list[str] = []
    needed: set[str] = set()
    pending = list(requirements)
    while pending:
        requirement = pending.pop(0)
        entry = locked.get(requirement.id)
        if entry is None:
            if requirement.id in index.ids:
                reasons.append(f"{requirement.id} is needed but not locked")
            continue
        if not requirement.range.admits(Version.parse(entry.version)):
            reasons.append(
                f"locked {entry.id} {entry.version} is outside {requirement.range} from "
                f"{requirement.source}"
            )
        if entry.id in needed:
            continue
        needed.add(entry.id)
        installed = index.find(entry.id, entry.version)
        if installed is not None:  # if it isn't, K10 says so; its `requires` can't be read
            pending.extend(pack_requirements(installed))
    reasons.extend(f"{pack_id} is locked but nothing needs it" for pack_id in set(locked) - needed)
    return sorted(set(reasons))
