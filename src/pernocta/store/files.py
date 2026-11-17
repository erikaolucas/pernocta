"""One model file: parse it into records, or emit records in canonical form (record-format §5)."""

from __future__ import annotations

import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from pernocta import files, format_version
from pernocta.model.names import owner_of
from pernocta.problems import Location, Problem
from pernocta.store.codecs import describe, emit_field_lines, parse_fields
from pernocta.store.specs import RecordSpec
from pernocta.vocabulary import PROJECT

HEADER = (
    "# pernocta model file. Written by pernocta; do not edit by hand (ADR 0010).\n"
    "# Format: docs/spec/record-format.md.\n"
)
PACK_HEADER = "# pernocta pack file. Format: docs/spec/record-format.md.\n"


@dataclass(frozen=True)
class ParsedRecord:
    record: Any
    location: Location


def record_key(spec: RecordSpec, record: object) -> str:
    return cast(str, getattr(record, spec.key))


def emit_record(spec: RecordSpec, record: object) -> str:
    lines = [f"[[{spec.type}]]", *emit_field_lines(record, spec.fields, spec.dotted)]
    return "\n".join(lines) + "\n"


def emit_file(spec: RecordSpec, records: Iterable[object], header: str = HEADER) -> str:
    """C2 and C3: the header and the format version, then records sorted by key, one blank
    line apart."""
    ordered = sorted(records, key=lambda record: record_key(spec, record))
    return "\n".join((header, format_version.LINE, *(emit_record(spec, r) for r in ordered)))


def parse_file(
    spec: RecordSpec, text: str, display: Path, owner: str = PROJECT
) -> tuple[list[ParsedRecord], list[Problem]]:
    """Parse one file of `spec` records. `display` is the path used in messages.

    `owner` is whoever the file belongs to: the project, or a pack's ID. Definitions in a
    registry namespace must belong to it (ADR 0014 §3).
    """
    key = ("parse_file", id(spec), display, owner, files.digest(text.encode("utf-8")))
    records, problems = files.memo(key, lambda: _parse_file(spec, text, display, owner))
    return list(records), list(problems)


def _parse_file(
    spec: RecordSpec, text: str, display: Path, owner: str
) -> tuple[tuple[ParsedRecord, ...], tuple[Problem, ...]]:
    file_location = Location(file=display)
    if text.startswith("\ufeff"):
        return (), (Problem(file_location, "starts with a byte-order mark (rule C1)"),)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        return (), (Problem(file_location, f"invalid TOML: {error}"),)

    if message := format_version.problem(data.get("format")):
        return (), (Problem(replace(file_location, field="format"), message),)
    problems: list[Problem] = []
    for top_level_key in data:
        if top_level_key not in (spec.type, "format"):
            problems.append(
                Problem(
                    file_location,
                    f"unexpected top-level key {top_level_key!r}: "
                    f"{display.name} holds only [[{spec.type}]] records",
                )
            )
    raw_records = data.get(spec.type, [])
    if not isinstance(raw_records, list):
        problems.append(Problem(file_location, f"`{spec.type}` must be an array of tables"))
        return (), tuple(problems)
    items = cast(list[object], raw_records)

    header = f"[[{spec.type}]]"
    header_lines = [
        n for n, line in enumerate(text.splitlines(), start=1) if line.strip() == header
    ]
    lines_known = len(header_lines) == len(items)

    records: list[ParsedRecord] = []
    for index, item in enumerate(items):
        location = Location(file=display, line=header_lines[index] if lines_known else None)
        if not isinstance(item, dict):
            problems.append(Problem(location, f"expected a table, got {describe(item)}"))
            continue
        table = cast(dict[str, object], item)
        key = table.get(spec.key)
        location = replace(location, record=key if isinstance(key, str) else None)
        kwargs, errors = parse_fields(table, spec.fields, spec.dotted)
        problems.extend(
            Problem(replace(location, field=field), message) for field, message in errors
        )
        if errors:
            continue
        record = spec.cls(**kwargs)
        if spec.owned and owner_of(name := record_key(spec, record)) != owner:
            problems.append(
                Problem(
                    replace(location, field=spec.key),
                    f"{name!r} is outside the namespace of {owner!r}: names defined here are "
                    f"{owner!r} or start with '{owner}.'",
                )
            )
            continue
        if spec.validate is not None and (message := spec.validate(record)) is not None:
            problems.append(Problem(location, message))
            continue
        records.append(ParsedRecord(record, location))
    return tuple(records), tuple(problems)


@dataclass(frozen=True)
class Indexed:
    """Parsed records gathered by type: `collections[stem][key]`, with their locations."""

    collections: dict[str, dict[str, Any]]
    locations: dict[tuple[str, str], Location]  # (record type, key) → location

    def locate(self, record_type: str, key: str) -> Location:
        return self.locations.get((record_type, key), Location(record=key))


def index_records(
    specs: Iterable[RecordSpec], parsed: Mapping[str, list[ParsedRecord]], problems: list[Problem]
) -> Indexed:
    """Key each record type's records; a repeated key is a problem."""
    collections: dict[str, dict[str, Any]] = {}
    locations: dict[tuple[str, str], Location] = {}
    for spec in specs:
        collection: dict[str, Any] = {}
        for item in parsed.get(spec.type, []):
            key = record_key(spec, item.record)
            if key in collection:
                problems.append(
                    Problem(
                        item.location,
                        f"duplicate {spec.key} {key}, also at {locations[spec.type, key]}",
                    )
                )
                continue
            collection[key] = item.record
            locations[spec.type, key] = item.location
        collections[spec.stem] = collection
    return Indexed(collections, locations)
