"""Template contexts on disk (ADR 0017 §1, ADR 0026 §2): one directory per template.

A template context (a project's `pernocta/templates/`, or a pack's `templates/`) holds one
directory per template, named after it in snake_case. Each holds the template's record
files: `elements.toml`, `ports.toml`, `connections.toml`, `instances.toml` and
`invariants.toml`, in canonical form. A template is referenced as `<owner>:<name>`, and its
records as `<owner>:<ID>`: IDs are unique across an owner's templates.

A record belongs to the template whose directory holds it. A template's records stay within
it: an element's parent, a port's element, a connection's ports and an invariant's
references are records of the same template.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from pernocta import files
from pernocta.model.model import Model
from pernocta.model.names import is_snake_name, selected_kind
from pernocta.model.records import Connection, Element, Invariant, Port
from pernocta.problems import Location, Problem
from pernocta.store.files import HEADER, Indexed, ParsedRecord, emit_file, index_records, parse_file
from pernocta.store.specs import TEMPLATE_SPECS
from pernocta.vocabulary import PROJECT

TEMPLATE_FILES = {spec.stem: spec for spec in TEMPLATE_SPECS}
FLAT = (
    "templates are directories since record-format revision 13: one per template, named "
    "after it, holding its record files (ADR 0026)"
)


def read_texts(directory: Path, display: Path, problems: list[Problem]) -> dict[Path, str]:
    """Each template's record files under `directory`, keyed by `<display>/<template>/<file>`."""
    texts: dict[Path, str] = {}
    if not files.is_dir(directory):
        return texts
    for entry in files.iterdir(directory):
        where = Location(file=display / entry.name)
        if files.is_file(entry):
            known = entry.suffix == ".toml" and entry.stem in TEMPLATE_FILES
            problems.append(Problem(where, FLAT if known else "unknown template file"))
            continue
        if not is_snake_name(entry.name):
            problems.append(Problem(where, "a template's directory is its name, in snake_case"))
            continue
        for item in files.iterdir(entry):
            relative = display / entry.name / item.name
            if not (files.is_file(item) and item.suffix == ".toml" and item.stem in TEMPLATE_FILES):
                problems.append(Problem(Location(file=relative), "unknown template file"))
                continue
            try:
                texts[relative] = files.read_bytes(item).decode("utf-8")
            except UnicodeDecodeError:
                problems.append(Problem(Location(file=relative), "not UTF-8"))
    return dict(sorted(texts.items()))


def index_texts(
    texts: Mapping[Path, str], problems: list[Problem], owner: str = PROJECT
) -> Indexed:
    parsed: dict[str, list[ParsedRecord]] = defaultdict(list)
    for path, text in texts.items():
        spec = TEMPLATE_FILES[path.stem]
        records, file_problems = parse_file(spec, text, path, owner)
        parsed[spec.type].extend(records)
        problems.extend(file_problems)
    return index_records(TEMPLATE_SPECS, parsed, problems)


def context(indexed: Indexed, problems: list[Problem]) -> Model:
    """The template context as a model: every record with the template whose directory holds
    it, and a problem for each record that reaches into another template."""
    template_of: dict[str, str] = {}
    for (_, key), location in indexed.locations.items():
        if location.file is not None:
            template_of[key] = location.file.parent.name
    model = replace(Model(**indexed.collections), template_of=template_of)  # pyright: ignore[reportArgumentType] (record stems only)
    for record_type, records in (
        ("element", model.elements),
        ("port", model.ports),
        ("connection", model.connections),
        ("invariant", model.invariants),
    ):
        for key in sorted(records):
            for other in _reaches(model, records[key]):
                if template_of.get(other) not in (None, template_of[key]):
                    problems.append(
                        Problem(
                            indexed.locate(record_type, key),
                            f"belongs to template {template_of[key]} but refers to {other}, "
                            f"of template {template_of[other]}: a template's records stay "
                            "within it (ADR 0026)",
                        )
                    )
    return model


def _reaches(model: Model, record: Element | Port | Connection | Invariant) -> list[str]:
    """The records this one refers to within its context."""
    match record:
        case Element():
            return [] if record.parent is None else [record.parent]
        case Port():
            listed = {p for inputs in record.affected_by.values() for p in inputs}
            return sorted({record.element, *(listed & model.ports.keys())})
        case Connection():
            return sorted({record.from_port, record.to_port})
        case Invariant():
            refs = record.from_refs | record.to_refs | record.within | record.unless_through
            return sorted(r for r in refs if selected_kind(r) is None)


def render(model: Model, display: Path, header: str = HEADER) -> dict[Path, str]:
    """The canonical files of a template context, keyed by `<display>/<template>/<file>`."""
    rendered: dict[Path, str] = {}
    for spec in TEMPLATE_SPECS:
        groups: dict[str, list[Any]] = defaultdict(list)
        records: Mapping[str, Any] = getattr(model, spec.stem)
        for key, record in records.items():
            name = model.template_of.get(key) if spec.type == "instance" else None
            name = name or model.template_name(record)
            if name is None:
                raise ValueError(f"{spec.type} {key} belongs to no template")
            groups[name].append(record)
        for name, members in groups.items():
            rendered[display / name / f"{spec.stem}.toml"] = emit_file(spec, members, header)
    return dict(sorted(rendered.items()))
