"""The user-global packs directory (ADR 0014 §6) and an index of what is installed there.

Packs live in `<packs dir>/<id>/<version>/`. Scanning reads only manifests; a pack is
loaded in full once resolution has chosen it. A directory that can't be used is K7, kept
by pack ID so that only packs relevant to a project are reported.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import platformdirs

from pernocta import files
from pernocta.semver import Version
from pernocta.store.manifest import MANIFEST, PackManifest, check_pack_id, load_manifest
from pernocta.store.problems import Finding, LoadError, Location, Severity

ENVIRONMENT = "PERNOCTA_PACKS_DIR"


def default_packs_dir() -> Path:
    """`$PERNOCTA_PACKS_DIR`, or `<user data dir>/pernocta/packs` from platformdirs."""
    override = os.environ.get(ENVIRONMENT)
    if override:
        return Path(override)
    return platformdirs.user_data_path("pernocta") / "packs"


@dataclass(frozen=True, slots=True)
class Installed:
    """One installed version of a pack: its manifest, read without loading the pack."""

    manifest: PackManifest
    version: Version
    root: Path

    @property
    def id(self) -> str:
        return self.manifest.id

    @property
    def display(self) -> Path:
        return Path(self.manifest.id, self.manifest.version)


@dataclass(frozen=True)
class PackIndex:
    root: Path
    packs: Mapping[str, tuple[Installed, ...]]  # pack ID → its usable versions, newest first
    problems: Mapping[str, tuple[Finding, ...]] = field(
        default_factory=dict[str, tuple[Finding, ...]]
    )  # pack ID → K7 for its unusable directories

    @property
    def ids(self) -> frozenset[str]:
        return frozenset(self.packs)

    def versions(self, pack_id: str) -> tuple[Installed, ...]:
        return self.packs.get(pack_id, ())

    def find(self, pack_id: str, version: str) -> Installed | None:
        return next((p for p in self.versions(pack_id) if p.manifest.version == version), None)


def _unusable(pack_id: str, where: Path, message: str) -> tuple[str, Finding]:
    finding = Finding("K7", Severity.WARNING, f"not used: {message}", Location(file=where))
    return pack_id, finding


def scan(root: Path) -> PackIndex:
    """Index the packs installed under `root`. A missing directory holds no packs."""
    found: defaultdict[str, list[Installed]] = defaultdict(list)
    problems: defaultdict[str, list[Finding]] = defaultdict(list)
    if not files.is_dir(root):
        return PackIndex(root, {})
    for id_dir in sorted(p for p in files.iterdir(root) if files.is_dir(p)):
        for version_dir in sorted(p for p in files.iterdir(id_dir) if files.is_dir(p)):
            where = Path(id_dir.name, version_dir.name)
            problem = _check(id_dir.name, version_dir, where, found)
            if problem is not None:
                problems[problem[0]].append(problem[1])
    packs: dict[str, tuple[Installed, ...]] = {}
    for pack_id, versions in sorted(found.items()):
        by_precedence: defaultdict[object, list[Installed]] = defaultdict(list)
        for installed in versions:
            by_precedence[installed.version.precedence].append(installed)
        usable: list[Installed] = []
        for same in by_precedence.values():
            if len(same) == 1:
                usable.extend(same)
                continue
            message = "several builds of one version: " + ", ".join(
                sorted(p.manifest.version for p in same)
            )
            for installed in same:
                problems[pack_id].append(_unusable(pack_id, installed.display, message)[1])
        packs[pack_id] = tuple(sorted(usable, key=lambda p: p.version.precedence, reverse=True))
    return PackIndex(
        root,
        {pack_id: versions for pack_id, versions in packs.items() if versions},
        {pack_id: tuple(findings) for pack_id, findings in sorted(problems.items())},
    )


def _check(
    pack_id: str, version_dir: Path, where: Path, found: defaultdict[str, list[Installed]]
) -> tuple[str, Finding] | None:
    if check_pack_id(pack_id) is not None:
        return _unusable(pack_id, where, f"{pack_id!r} is not a pack ID")
    try:
        version = Version.parse(version_dir.name)
    except ValueError:
        return _unusable(pack_id, where, f"{version_dir.name!r} is not a semver version")
    try:
        manifest = load_manifest(version_dir, where / MANIFEST)
    except LoadError as error:
        problems = "; ".join(str(problem) for problem in error.problems)
        return _unusable(pack_id, where, f"its manifest can't be read: {problems}")
    if (manifest.id, manifest.version) != (pack_id, version_dir.name):
        return _unusable(
            pack_id,
            where,
            f"its manifest says {manifest.id} {manifest.version}, but it is installed as "
            f"{pack_id}/{version_dir.name}",
        )
    found[pack_id].append(Installed(manifest, version, version_dir))
    return None
