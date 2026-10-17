"""The model store: the `pernocta/model/` files as the source of truth (ADR 0001, ADR 0002)."""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pernocta.model.model import Model
from pernocta.store.config import Config, load_config
from pernocta.store.files import ParsedRecord, emit_file, index_records, parse_file, record_key
from pernocta.store.icons import icon_findings
from pernocta.store.integrity import integrity_findings
from pernocta.store.problems import Finding, LoadError, Location, Problem, Severity
from pernocta.store.specs import KIND, MODEL_SPECS, SPECS_BY_STEM, RecordSpec

MODEL_STEMS = {spec.stem: spec for spec in MODEL_SPECS}

MODEL_DIR = Path("model")


@dataclass(frozen=True)
class LoadResult:
    model: Model
    findings: tuple[Finding, ...]
    config: Config
    locations: Mapping[tuple[str, str], Location]  # (record type, key) → location

    def locate(self, record_type: str, key: str) -> Location:
        return self.locations.get((record_type, key), Location(record=key))


class ModelStore:
    """Reads and writes one project's `pernocta/` directory."""

    def __init__(self, pernocta_dir: Path) -> None:
        self.dir = pernocta_dir
        self.model_dir = pernocta_dir / MODEL_DIR

    # ---- loading

    def load(self) -> LoadResult:
        """Load and validate the model. Raises LoadError; returns findings otherwise."""
        config = load_config(self.dir)
        problems: list[Problem] = []
        texts = self._read_model_files(problems)

        parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
        for relative, text in texts.items():
            spec = self._spec_for(relative)
            records, file_problems = parse_file(spec, text, relative)
            parsed[spec.type].extend(records)
            problems.extend(file_problems)

        indexed = index_records(MODEL_SPECS, parsed, problems)
        if problems:
            raise LoadError(problems)

        model = Model(**indexed.collections)
        by_id = {key: location for (_, key), location in indexed.locations.items()}
        findings = integrity_findings(model, lambda key: by_id.get(key, Location(record=key)))
        findings += icon_findings(
            model.kinds.values(), config.root, lambda name: indexed.locate(KIND.type, name)
        )
        findings += self._canonical_findings(model, config, texts)
        return LoadResult(
            model=model, findings=tuple(findings), config=config, locations=indexed.locations
        )

    def _spec_for(self, relative: Path) -> RecordSpec:
        stem = relative.parent.name if relative.parent != MODEL_DIR else relative.stem
        return MODEL_STEMS[stem]

    def _read_model_files(self, problems: list[Problem]) -> dict[Path, str]:
        """Every model file, keyed by its path relative to `pernocta/`."""
        texts: dict[Path, str] = {}
        if not self.model_dir.is_dir():
            return texts
        for entry in sorted(self.model_dir.iterdir()):
            relative = MODEL_DIR / entry.name
            stem = entry.stem if entry.is_file() else entry.name
            if stem in SPECS_BY_STEM and stem not in MODEL_STEMS:
                what = SPECS_BY_STEM[stem].type
                problems.append(
                    Problem(Location(file=relative), f"{what} records belong in packs (ADR 0014)")
                )
            elif entry.is_file() and entry.suffix == ".toml" and stem not in MODEL_STEMS:
                problems.append(Problem(Location(file=relative), "unknown model file"))
            elif entry.is_dir() and stem not in MODEL_STEMS:
                problems.append(Problem(Location(file=relative), "unknown model directory"))
        for spec in MODEL_SPECS:
            single = self.model_dir / f"{spec.stem}.toml"
            shards = self.model_dir / spec.stem
            if single.is_file() and shards.is_dir():
                problems.append(
                    Problem(
                        Location(file=MODEL_DIR / single.name),
                        f"{spec.stem} is stored both as a file and as shards",
                    )
                )
                continue
            paths = (
                sorted(shards.glob("*.toml"))
                if shards.is_dir()
                else [single]
                if single.is_file()
                else []
            )
            for path in paths:
                relative = path.relative_to(self.dir)
                try:
                    texts[relative] = path.read_bytes().decode("utf-8")
                except UnicodeDecodeError:
                    problems.append(Problem(Location(file=relative), "not UTF-8"))
        return texts

    def _canonical_findings(
        self, model: Model, config: Config, texts: dict[Path, str]
    ) -> list[Finding]:
        """S1: files that differ from what the writer would produce."""
        rendered = self.render(model, config)
        findings: list[Finding] = []
        for relative in sorted(set(texts) | set(rendered)):
            actual, expected = texts.get(relative), rendered.get(relative)
            if actual == expected:
                continue
            if expected is None:
                message = "holds no records in canonical form; the next write removes it"
            elif actual is None:
                message = "missing: its records are stored elsewhere; the next write moves them"
            else:
                message = "not in canonical form; the next write rewrites it"
            findings.append(Finding("S1", Severity.INFO, message, Location(file=relative)))
        return findings

    # ---- writing

    def render(self, model: Model, config: Config | None = None) -> dict[Path, str]:
        """The canonical file set for `model`, keyed by path relative to `pernocta/`."""
        config = config or load_config(self.dir)
        files: dict[Path, str] = {}
        for spec in MODEL_SPECS:
            records: list[Any] = list(getattr(model, spec.stem).values())
            if not records:
                continue
            length = config.shards.get(spec.type, 0)
            if length == 0:
                files[MODEL_DIR / f"{spec.stem}.toml"] = emit_file(spec, records)
                continue
            groups: dict[str, list[Any]] = defaultdict(list)
            for record in records:
                groups[record_key(spec, record)[2 : 2 + length]].append(record)
            for shard, members in groups.items():
                files[MODEL_DIR / spec.stem / f"{shard}.toml"] = emit_file(spec, members)
        return files

    def save(self, model: Model) -> list[Path]:
        """Write `model` canonically. Only changed files are touched. Returns the changed paths."""
        desired = self.render(model)
        existing = self._existing_model_files()
        changed: list[Path] = []
        for relative, text in sorted(desired.items()):
            path = self.dir / relative
            data = text.encode("utf-8")
            if path.is_file() and path.read_bytes() == data:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.tmp")
            temporary.write_bytes(data)
            os.replace(temporary, path)
            changed.append(relative)
        for relative in sorted(existing - desired.keys()):
            (self.dir / relative).unlink()
            changed.append(relative)
        for spec in MODEL_SPECS:
            shard_dir = self.model_dir / spec.stem
            if shard_dir.is_dir() and not any(shard_dir.iterdir()):
                shard_dir.rmdir()
        return changed

    def _existing_model_files(self) -> set[Path]:
        found: set[Path] = set()
        for spec in MODEL_SPECS:
            single = self.model_dir / f"{spec.stem}.toml"
            if single.is_file():
                found.add(single.relative_to(self.dir))
            shard_dir = self.model_dir / spec.stem
            if shard_dir.is_dir():
                found.update(path.relative_to(self.dir) for path in shard_dir.glob("*.toml"))
        return found
