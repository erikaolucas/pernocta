"""Loading one pack directory (ADR 0014 §1): read-only, through the project's record specs.

A pack's record files sit at its root (`kinds.toml`, `protocols.toml`, `types.toml`,
`domains.toml`). They are parsed with the pack's ID as owner, so every name they define
must be in the pack's namespace. Which packs a project uses, and where they are found, is
resolution's job (slice 1 step 3f); this module loads one directory it is given.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pernocta.model.records import DomainDef, Kind, Protocol, TypeDef
from pernocta.store.files import PACK_HEADER, ParsedRecord, emit_file, index_records, parse_file
from pernocta.store.icons import icon_findings
from pernocta.store.manifest import MANIFEST, PackManifest, load_manifest
from pernocta.store.problems import Finding, LoadError, Location, Problem, Severity
from pernocta.store.specs import KIND, MODEL_SPECS, PACK_SPECS

PACK_FILES = {spec.stem: spec for spec in PACK_SPECS}
MODEL_ONLY = {spec.stem: spec for spec in MODEL_SPECS if spec.stem not in PACK_FILES}
CODE_DIR = "code"


@dataclass(frozen=True)
class Pack:
    manifest: PackManifest
    root: Path  # the pack's directory, against which its paths resolve
    protocols: Mapping[str, Protocol]
    kinds: Mapping[str, Kind]
    types: Mapping[str, TypeDef]
    domains: Mapping[str, DomainDef]
    locations: Mapping[tuple[str, str], Location]  # (record type, name) → location

    @property
    def display(self) -> Path:
        """How the pack's files are named in messages: `<id>/<version>/…`."""
        return Path(self.manifest.id, self.manifest.version)


@dataclass(frozen=True)
class PackLoadResult:
    pack: Pack
    findings: tuple[Finding, ...]


def load_pack(root: Path) -> PackLoadResult:
    """Load the pack in `root`. Raises LoadError with every problem found."""
    manifest = load_manifest(root, Path(root.parent.name, root.name, MANIFEST))
    display = Path(manifest.id, manifest.version)
    problems: list[Problem] = []
    texts = _read_pack_files(root, display, manifest, problems)

    parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
    for stem, text in texts.items():
        spec = PACK_FILES[stem]
        records, file_problems = parse_file(spec, text, display / f"{stem}.toml", manifest.id)
        parsed[spec.type].extend(records)
        problems.extend(file_problems)
    indexed = index_records(PACK_SPECS, parsed, problems)
    if problems:
        raise LoadError(problems)

    collections = cast(dict[str, Any], indexed.collections)
    pack = Pack(
        manifest=manifest,
        root=root,
        protocols=collections["protocols"],
        kinds=collections["kinds"],
        types=collections["types"],
        domains=collections["domains"],
        locations=indexed.locations,
    )
    findings = icon_findings(
        pack.kinds.values(), root, lambda name: indexed.locate(KIND.type, name)
    )
    findings += _canonical_findings(pack, texts)
    return PackLoadResult(pack, tuple(findings))


def _read_pack_files(
    root: Path, display: Path, manifest: PackManifest, problems: list[Problem]
) -> dict[str, str]:
    """The pack's record files by stem; problems for anything a pack may not hold."""
    texts: dict[str, str] = {}
    for entry in sorted(root.iterdir()):
        where = Location(file=display / entry.name)
        stem = entry.stem if entry.is_file() else entry.name
        if stem in MODEL_ONLY and (entry.is_dir() or entry.suffix == ".toml"):
            what = MODEL_ONLY[stem].type
            problems.append(Problem(where, f"packs don't hold {what} records (ADR 0014 §1)"))
        elif entry.is_file() and entry.suffix == ".toml" and entry.name != MANIFEST:
            if stem not in PACK_FILES:
                problems.append(Problem(where, "unknown pack file"))
                continue
            try:
                texts[stem] = entry.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                problems.append(Problem(where, "not UTF-8"))
    has_code_dir = (root / CODE_DIR).is_dir()
    if manifest.has_code and not has_code_dir:
        problems.append(
            Problem(Location(file=display / MANIFEST, field="code"), f"no {CODE_DIR}/ directory")
        )
    elif has_code_dir and not manifest.has_code:
        problems.append(
            Problem(
                Location(file=display / CODE_DIR),
                f"code without a [code] table in {MANIFEST}: it would never be loaded",
            )
        )
    return texts


def _canonical_findings(pack: Pack, texts: Mapping[str, str]) -> list[Finding]:
    """S1 for pack files that differ from canonical form. pernocta never rewrites them."""
    findings: list[Finding] = []
    for stem, text in sorted(texts.items()):
        records: list[Any] = list(getattr(pack, stem).values())
        if text != emit_file(PACK_FILES[stem], records, PACK_HEADER):
            findings.append(
                Finding(
                    "S1",
                    Severity.INFO,
                    "not in canonical form (pernocta doesn't rewrite pack files)",
                    Location(file=pack.display / f"{stem}.toml"),
                )
            )
    return findings
