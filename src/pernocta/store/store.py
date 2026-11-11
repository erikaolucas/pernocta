"""The model store: the `pernocta/model/` files as the source of truth (ADR 0001, ADR 0002),
and the project's own templates in `pernocta/templates/`, one directory per template
(ADR 0017 §1, ADR 0026 §2)."""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pernocta import files
from pernocta.model.model import Model
from pernocta.store import templates as template_files

if TYPE_CHECKING:
    from pernocta.requirements import Requirement
from pernocta.store.config import Config, load_config
from pernocta.store.files import (
    Indexed,
    ParsedRecord,
    emit_file,
    index_records,
    parse_file,
    record_key,
)
from pernocta.store.icons import icon_findings
from pernocta.store.integrity import integrity_findings
from pernocta.store.problems import Finding, LoadError, Location, Problem, Severity
from pernocta.store.specs import (
    KIND,
    MODEL_SPECS,
    RETIRED_STEMS,
    SPECS_BY_STEM,
    RecordSpec,
)

MODEL_DIR = Path("model")
TEMPLATE_DIR = Path("templates")


@dataclass(frozen=True)
class LoadResult:
    model: Model
    findings: tuple[Finding, ...]
    config: Config
    locations: Mapping[tuple[str, str], Location]  # (record type, key) → location
    # The project's template context (ADR 0017 §1, ADR 0026 §2): one directory per template
    # in `templates/`, referenced from the model as `custom:<name>` and `custom:<ID>`.
    templates: Model = field(default_factory=Model)
    template_locations: Mapping[tuple[str, str], Location] = field(
        default_factory=dict[tuple[str, str], Location]
    )
    # Requirement files (record-format §7), by ID.
    requirements: Mapping[str, Requirement] = field(default_factory=dict[str, "Requirement"])
    # Every file read, by path relative to `pernocta/`: what a write compares against.
    files: Mapping[Path, str] = field(default_factory=dict[Path, str])

    def locate(self, record_type: str, key: str) -> Location:
        return self.locations.get((record_type, key), Location(record=key))

    def locate_template(self, record_type: str, key: str) -> Location:
        return self.template_locations.get((record_type, key), Location(record=key))


type Changes = Mapping[Path, str | None]  # path relative to `pernocta/` → text, None: remove


class StaleFiles(Exception):
    """Files that changed on disk after they were read: a write would overwrite them."""

    def __init__(self, files: list[Path]) -> None:
        super().__init__(", ".join(str(f) for f in files))
        self.files = files


@dataclass(frozen=True)
class _Directory:
    """One directory of record files: `model/`."""

    path: Path  # relative to `pernocta/`
    specs: tuple[RecordSpec, ...]

    @property
    def stems(self) -> Mapping[str, RecordSpec]:
        return {spec.stem: spec for spec in self.specs}


MODEL = _Directory(MODEL_DIR, MODEL_SPECS)


class ModelStore:
    """Reads and writes one project's `pernocta/` directory."""

    def __init__(self, pernocta_dir: Path) -> None:
        self.dir = pernocta_dir
        self.model_dir = pernocta_dir / MODEL_DIR

    # ---- loading

    def load(self, overrides: Changes | None = None) -> LoadResult:
        """Load and validate the model and the project's templates. Raises LoadError;
        returns findings otherwise. `overrides` replace files' contents (None: the file is
        gone), so a change can be checked before it is written."""
        from pernocta.requirements import load_requirements
        from pernocta.requirements.links import link_findings

        config = load_config(self.dir)
        problems: list[Problem] = []
        texts = self._read_files(MODEL, problems, overrides)
        template_texts = self._read_templates(problems, overrides)
        indexed = self._index(MODEL, texts, problems)
        template_indexed = template_files.index_texts(template_texts, problems)
        templates = template_files.context(template_indexed, problems)
        self._shared_ids(indexed.locations, template_indexed.locations, problems)
        requirements = load_requirements(self.dir, config.root, overrides)
        problems += requirements.problems
        if problems:
            raise LoadError(problems)

        model = Model(**indexed.collections)  # pyright: ignore[reportArgumentType] (record stems only)
        findings = integrity_findings(model, _by_id(indexed.locations))
        # Templates are general on purpose: only definite errors are reported (ADR 0017 §1).
        findings += [
            finding
            for finding in integrity_findings(templates, _by_id(template_indexed.locations))
            if finding.severity is Severity.ERROR
        ]
        findings += icon_findings(
            model.kinds.values(), config.root, lambda name: indexed.locate(KIND.type, name)
        )
        findings += self._canonical_findings(model, templates, config, texts | template_texts)
        findings += requirements.findings
        findings += link_findings(model, requirements.requirements, indexed.locate)
        return LoadResult(
            model=model,
            findings=tuple(findings),
            config=config,
            locations=indexed.locations,
            templates=templates,
            template_locations=template_indexed.locations,
            requirements=requirements.requirements,
            files={
                **texts,
                **template_texts,
                **{r.file: r.text for r in requirements.requirements.values()},
            },
        )

    def _index(
        self, directory: _Directory, texts: dict[Path, str], problems: list[Problem]
    ) -> Indexed:
        parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
        for relative, text in texts.items():
            stem = relative.parent.name if relative.parent != directory.path else relative.stem
            spec = directory.stems[stem]
            records, file_problems = parse_file(spec, text, relative)
            parsed[spec.type].extend(records)
            problems.extend(file_problems)
        return index_records(directory.specs, parsed, problems)

    @staticmethod
    def _shared_ids(
        model: Mapping[tuple[str, str], Location],
        templates: Mapping[tuple[str, str], Location],
        problems: list[Problem],
    ) -> None:
        """A bare ID names one thing in a project: the model and its templates share none."""
        for (_, key), location in sorted(templates.items(), key=lambda item: item[0][1]):
            clash = next((loc for (_, k), loc in model.items() if k == key), None)
            if clash is not None:
                problems.append(Problem(location, f"ID {key} is also used at {clash}"))

    def _read_templates(
        self, problems: list[Problem], overrides: Changes | None = None
    ) -> dict[Path, str]:
        """Every template's record files, keyed by path relative to `pernocta/`."""
        texts = template_files.read_texts(self.dir / TEMPLATE_DIR, TEMPLATE_DIR, problems)
        for relative, text in (overrides or {}).items():
            if relative.parts[0] != TEMPLATE_DIR.name:
                continue
            if text is None:
                texts.pop(relative, None)
            else:
                texts[relative] = text
        return dict(sorted(texts.items()))

    def _read_files(
        self, directory: _Directory, problems: list[Problem], overrides: Changes | None = None
    ) -> dict[Path, str]:
        """Every record file in one directory, keyed by its path relative to `pernocta/`."""
        texts = self._read_disk(directory, problems)
        for relative, text in (overrides or {}).items():
            if relative.parts[0] != directory.path.name:
                continue
            if text is None:
                texts.pop(relative, None)
            else:
                texts[relative] = text
        return dict(sorted(texts.items()))

    def _read_disk(self, directory: _Directory, problems: list[Problem]) -> dict[Path, str]:
        texts: dict[Path, str] = {}
        root = self.dir / directory.path
        if not files.is_dir(root):
            return texts
        stems = directory.stems
        for entry in files.iterdir(root):
            relative = directory.path / entry.name
            stem = entry.stem if files.is_file(entry) else entry.name
            if stem in RETIRED_STEMS and (files.is_dir(entry) or entry.suffix == ".toml"):
                problems.append(Problem(Location(file=relative), RETIRED_STEMS[stem]))
            elif stem in SPECS_BY_STEM and stem not in stems:
                what = SPECS_BY_STEM[stem].type
                problems.append(
                    Problem(Location(file=relative), f"{what} records belong in packs (ADR 0014)")
                )
            elif files.is_file(entry) and entry.suffix == ".toml" and stem not in stems:
                problems.append(Problem(Location(file=relative), "unknown record file"))
            elif files.is_dir(entry) and stem not in stems:
                problems.append(Problem(Location(file=relative), "unknown record directory"))
        for spec in directory.specs:
            single = root / f"{spec.stem}.toml"
            shards = root / spec.stem
            if files.is_file(single) and files.is_dir(shards):
                problems.append(
                    Problem(
                        Location(file=directory.path / single.name),
                        f"{spec.stem} is stored both as a file and as shards",
                    )
                )
                continue
            paths = (
                [p for p in files.iterdir(shards) if p.suffix == ".toml"]
                if files.is_dir(shards)
                else [single]
                if files.is_file(single)
                else []
            )
            for path in paths:
                relative = path.relative_to(self.dir)
                try:
                    texts[relative] = files.read_bytes(path).decode("utf-8")
                except UnicodeDecodeError:
                    problems.append(Problem(Location(file=relative), "not UTF-8"))
        return texts

    def _canonical_findings(
        self, model: Model, templates: Model, config: Config, texts: dict[Path, str]
    ) -> list[Finding]:
        """S1: files that differ from what the writer would produce."""
        rendered = self.render(model, config, templates)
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

    def render(
        self, model: Model, config: Config | None = None, templates: Model | None = None
    ) -> dict[Path, str]:
        """The canonical file set for `model`, and for `templates` if given, keyed by path
        relative to `pernocta/`."""
        config = config or load_config(self.dir)
        files: dict[Path, str] = {}
        for spec in MODEL.specs:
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
        if templates is not None:
            files |= template_files.render(templates, TEMPLATE_DIR)
        return files

    def placement(
        self, model: Model, config: Config | None = None
    ) -> Callable[[str, str], Location]:
        """Where `render` puts each of the model's records: a `locate` for their file."""
        config = config or load_config(self.dir)
        paths: dict[tuple[str, str], Path] = {}
        for spec in MODEL.specs:
            length = config.shards.get(spec.type, 0)
            for record in getattr(model, spec.stem).values():
                key = record_key(spec, record)
                paths[spec.type, key] = (
                    MODEL_DIR / spec.stem / f"{key[2 : 2 + length]}.toml"
                    if length
                    else MODEL_DIR / f"{spec.stem}.toml"
                )

        def locate(record_type: str, key: str) -> Location:
            return Location(file=paths.get((record_type, key)), record=key)

        return locate

    def requirement_texts(self, model: Model, config: Config | None = None) -> dict[Path, str]:
        """The requirement files on disk, with their generated blocks up to date for `model`.
        Files that can't be read are left out: loading reports them."""
        from pernocta.requirements import load_requirements
        from pernocta.requirements.links import rendered

        loaded = load_requirements(self.dir)
        return rendered(model, loaded.requirements, self.placement(model, config))

    def save(self, model: Model, templates: Model | None = None) -> list[Path]:
        """Write `model`, and `templates` if given, canonically. Only changed files are
        touched. Returns the changed paths."""
        return self.write(self.changes(model, templates))

    def changes(self, model: Model, templates: Model | None = None) -> dict[Path, str | None]:
        """What writing `model`, and `templates` if given, would change: each file whose
        text differs from the disk, and None for each file it would remove. Requirement
        files are included when their generated block would change (structure-format RL2)."""
        desired = self.render(model, templates=templates)
        found: dict[Path, str | None] = {}
        for relative, text in desired.items():
            if self._current(relative) != text:
                found[relative] = text
        existing = self._existing_files(with_templates=templates is not None)
        for relative in existing - desired.keys():
            found[relative] = None
        for relative, text in self.requirement_texts(model).items():
            if self._current(relative) != text:
                found[relative] = text
        return dict(sorted(found.items()))

    def write(self, changes: Changes, expected: Mapping[Path, str] | None = None) -> list[Path]:
        """Apply `changes`, each file atomically. With `expected` (what a load read), refuse
        with StaleFiles, writing nothing, if any file to change differs from it now."""
        if expected is not None:
            stale = [p for p in sorted(changes) if self._current(p) != expected.get(p)]
            if stale:
                raise StaleFiles(stale)
        changed: list[Path] = []
        for relative, text in sorted(changes.items()):
            path = self.dir / relative
            if text is None:
                if path.is_file():
                    path.unlink()
                    changed.append(relative)
                continue
            changed += self.write_texts({relative: text})
        for spec in MODEL.specs:
            shard_dir = self.dir / MODEL_DIR / spec.stem
            if shard_dir.is_dir() and not any(shard_dir.iterdir()):
                shard_dir.rmdir()
        template_root = self.dir / TEMPLATE_DIR
        if template_root.is_dir():
            for template_dir in template_root.iterdir():
                if template_dir.is_dir() and not any(template_dir.iterdir()):
                    template_dir.rmdir()
        return changed

    def _current(self, relative: Path) -> str | None:
        """A file's text as it is on disk now, or None if there is none (or it isn't text)."""
        try:
            return (self.dir / relative).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def write_texts(self, texts: Mapping[Path, str]) -> list[Path]:
        """Write files by path relative to `pernocta/`, each atomically; only those whose
        content differs. Requirement files go through here: pernocta writes their generated
        block, and nothing else of them (record-format §7)."""
        changed: list[Path] = []
        for relative, text in sorted(texts.items()):
            path = self.dir / relative
            data = text.encode("utf-8")
            if path.is_file() and path.read_bytes() == data:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.tmp")
            temporary.write_bytes(data)
            os.replace(temporary, path)
            changed.append(relative)
        return changed

    def _existing_files(self, with_templates: bool) -> set[Path]:
        found: set[Path] = set()
        root = self.dir / MODEL_DIR
        for spec in MODEL.specs:
            single = root / f"{spec.stem}.toml"
            if single.is_file():
                found.add(single.relative_to(self.dir))
            shard_dir = root / spec.stem
            if shard_dir.is_dir():
                found.update(path.relative_to(self.dir) for path in shard_dir.glob("*.toml"))
        if with_templates:
            for path in (self.dir / TEMPLATE_DIR).glob("*/*.toml"):
                if path.stem in template_files.TEMPLATE_FILES:
                    found.add(path.relative_to(self.dir))
        return found


def _by_id(locations: Mapping[tuple[str, str], Location]) -> Callable[[str], Location]:
    by_id = {key: location for (_, key), location in locations.items()}

    def locate(key: str) -> Location:
        return by_id.get(key, Location(record=key))

    return locate
