"""Loading one pack directory (ADR 0014 §1): read-only, through the project's record specs.

A pack's record files sit at its root (`kinds.toml`, `types.toml`, `domains.toml`). They
are parsed with the pack's ID as owner, so every name they define must be in the pack's
namespace. Its templates, if any, are a template context in `templates/` (ADR 0017 §1):
element, port, connection and invariant files, referenced as `<pack>:<ID>`.

Which packs a project uses, and where they are found, is resolution's job (slice 1 step
3f); this module loads one directory it is given.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pernocta import files
from pernocta.model.model import Model
from pernocta.model.records import DomainDef, Kind, TypeDef
from pernocta.store.files import PACK_HEADER, ParsedRecord, emit_file, index_records, parse_file
from pernocta.store.icons import icon_findings
from pernocta.store.integrity import integrity_findings
from pernocta.store.manifest import MANIFEST, PackManifest, load_manifest
from pernocta.store.problems import Finding, LoadError, Location, Problem, Severity
from pernocta.store.specs import KIND, MODEL_SPECS, PACK_SPECS, RETIRED_STEMS, TEMPLATE_SPECS

PACK_FILES = {spec.stem: spec for spec in PACK_SPECS}
MODEL_ONLY = {spec.stem: spec for spec in MODEL_SPECS if spec.stem not in PACK_FILES}
TEMPLATE_FILES = {spec.stem: spec for spec in TEMPLATE_SPECS}
CODE_DIR = "code"
TEMPLATE_DIR = "templates"


@dataclass(frozen=True)
class Pack:
    manifest: PackManifest
    root: Path  # the pack's directory, against which its paths resolve
    kinds: Mapping[str, Kind]
    types: Mapping[str, TypeDef]
    domains: Mapping[str, DomainDef]
    locations: Mapping[tuple[str, str], Location]  # (record type, name) → location
    templates: Model  # the pack's template context
    template_locations: Mapping[tuple[str, str], Location]  # (record type, ID) → location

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
    template_texts = _read_template_files(root, display, problems)

    parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
    for stem, text in texts.items():
        spec = PACK_FILES[stem]
        records, file_problems = parse_file(spec, text, display / f"{stem}.toml", manifest.id)
        parsed[spec.type].extend(records)
        problems.extend(file_problems)
    indexed = index_records(PACK_SPECS, parsed, problems)
    template_parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
    for stem, text in template_texts.items():
        spec = TEMPLATE_FILES[stem]
        where = display / TEMPLATE_DIR / f"{stem}.toml"
        records, file_problems = parse_file(spec, text, where, manifest.id)
        template_parsed[spec.type].extend(records)
        problems.extend(file_problems)
    template_indexed = index_records(TEMPLATE_SPECS, template_parsed, problems)
    if problems:
        raise LoadError(problems)

    collections = cast(dict[str, Any], indexed.collections)
    pack = Pack(
        manifest=manifest,
        root=root,
        kinds=collections["kinds"],
        types=collections["types"],
        domains=collections["domains"],
        locations=indexed.locations,
        templates=Model(**template_indexed.collections),  # pyright: ignore[reportArgumentType] (record stems only)
        template_locations=template_indexed.locations,
    )
    findings = icon_findings(
        pack.kinds.values(), root, lambda name: indexed.locate(KIND.type, name)
    )
    findings += _canonical_findings(pack, texts)
    findings += _template_findings(pack, template_texts)
    return PackLoadResult(pack, tuple(findings))


def _read_pack_files(
    root: Path, display: Path, manifest: PackManifest, problems: list[Problem]
) -> dict[str, str]:
    """The pack's record files by stem; problems for anything a pack may not hold."""
    texts: dict[str, str] = {}
    for entry in files.iterdir(root):
        where = Location(file=display / entry.name)
        stem = entry.stem if files.is_file(entry) else entry.name
        if stem in RETIRED_STEMS and (files.is_dir(entry) or entry.suffix == ".toml"):
            problems.append(Problem(where, RETIRED_STEMS[stem]))
        elif stem in MODEL_ONLY and (files.is_dir(entry) or entry.suffix == ".toml"):
            what = MODEL_ONLY[stem].type
            message = (
                f"a pack holds {what} records only as templates, in {TEMPLATE_DIR}/ (ADR 0017)"
                if stem in TEMPLATE_FILES
                else f"packs don't hold {what} records (ADR 0014 §1)"
            )
            problems.append(Problem(where, message))
        elif files.is_file(entry) and entry.suffix == ".toml" and entry.name != MANIFEST:
            if stem not in PACK_FILES:
                problems.append(Problem(where, "unknown pack file"))
                continue
            try:
                texts[stem] = files.read_bytes(entry).decode("utf-8")
            except UnicodeDecodeError:
                problems.append(Problem(where, "not UTF-8"))
    has_code_dir = files.is_dir(root / CODE_DIR)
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


def _read_template_files(root: Path, display: Path, problems: list[Problem]) -> dict[str, str]:
    """The pack's template files by stem, from `templates/`."""
    texts: dict[str, str] = {}
    directory = root / TEMPLATE_DIR
    if not files.is_dir(directory):
        return texts
    for entry in files.iterdir(directory):
        where = Location(file=display / TEMPLATE_DIR / entry.name)
        if not (files.is_file(entry) and entry.suffix == ".toml" and entry.stem in TEMPLATE_FILES):
            problems.append(Problem(where, "unknown template file"))
            continue
        try:
            texts[entry.stem] = files.read_bytes(entry).decode("utf-8")
        except UnicodeDecodeError:
            problems.append(Problem(where, "not UTF-8"))
    return texts


def _template_findings(pack: Pack, texts: Mapping[str, str]) -> list[Finding]:
    """Definite errors inside the pack's templates (ADR 0017 §1), and S1 for template files
    that differ from canonical form."""
    by_id = {key: location for (_, key), location in pack.template_locations.items()}
    findings = [
        finding
        for finding in integrity_findings(
            pack.templates, lambda key: by_id.get(key, Location(record=key))
        )
        if finding.severity is Severity.ERROR
    ]
    for stem, text in sorted(texts.items()):
        spec = TEMPLATE_FILES[stem]
        records: list[Any] = list(getattr(pack.templates, stem).values())
        if text != emit_file(spec, records, PACK_HEADER):
            findings.append(
                Finding(
                    "S1",
                    Severity.INFO,
                    "not in canonical form (pernocta doesn't rewrite pack files)",
                    Location(file=pack.display / TEMPLATE_DIR / f"{stem}.toml"),
                )
            )
    return findings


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
