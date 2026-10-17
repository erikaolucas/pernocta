"""One model file: parse it into records, or emit records in canonical form (record-format §5)."""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from pernocta.store.codecs import describe, emit_field_lines, parse_fields
from pernocta.store.problems import Location, Problem
from pernocta.store.specs import RecordSpec

HEADER = (
    "# pernocta model file. Written by pernocta; do not edit by hand (ADR 0010).\n"
    "# Format: docs/spec/record-format.md, version 1.\n"
)


@dataclass(frozen=True)
class ParsedRecord:
    record: Any
    location: Location


def record_key(spec: RecordSpec, record: object) -> str:
    return cast(str, getattr(record, spec.key))


def emit_record(spec: RecordSpec, record: object) -> str:
    lines = [f"[[{spec.type}]]", *emit_field_lines(record, spec.fields, spec.dotted)]
    return "\n".join(lines) + "\n"


def emit_file(spec: RecordSpec, records: Iterable[object]) -> str:
    """C2 and C3: the header, then records sorted by key, one blank line apart."""
    ordered = sorted(records, key=lambda record: record_key(spec, record))
    return HEADER + "\n" + "\n".join(emit_record(spec, record) for record in ordered)


def parse_file(
    spec: RecordSpec, text: str, display: Path
) -> tuple[list[ParsedRecord], list[Problem]]:
    """Parse one file of `spec` records. `display` is the path used in messages."""
    file_location = Location(file=display)
    if text.startswith("\ufeff"):
        return [], [Problem(file_location, "starts with a byte-order mark (rule C1)")]
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        return [], [Problem(file_location, f"invalid TOML: {error}")]

    problems: list[Problem] = []
    for top_level_key in data:
        if top_level_key != spec.type:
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
        return [], problems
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
        if spec.validate is not None and (message := spec.validate(record)) is not None:
            problems.append(Problem(location, message))
            continue
        records.append(ParsedRecord(record, location))
    return records, problems
