"""A pack's manifest, `pack.toml` (ADR 0014 §2, record-format §9.2).

The manifest is one table, written by the pack's author. Its fields use the same codecs as
model records, so errors read the same way and the JSON Schema comes from the same source.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pernocta.model.names import SNAKE_NAME, is_snake_name
from pernocta.store.codecs import DottedSpec, FieldSpec, InlineRecord, Integer, Text, parse_fields
from pernocta.store.problems import LoadError, Location, Problem
from pernocta.vocabulary import RESERVED_OWNERS

FORMAT = 1
MANIFEST = "pack.toml"

# semver.org's pattern for a version (2.0.0): pernocta's own scheme for pack versions.
SEMVER = (
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?"
)


def check_pack_id(text: str) -> str | None:
    """A pack ID is one snake_case segment that the core hasn't reserved."""
    if not is_snake_name(text):
        return f"a pack ID is one snake_case segment, got {text!r}"
    if text in RESERVED_OWNERS:
        return f"{text!r} is reserved and can't be a pack ID"
    return None


@dataclass(frozen=True, slots=True)
class PackCode:
    entry: str  # `<module>:<function>`, inside the pack's `code/` directory


@dataclass(frozen=True, slots=True)
class PackManifest:
    format: int
    id: str
    version: str
    title: str
    license: str
    description: str | None = None
    code: PackCode | None = None
    requires: Mapping[str, str] = field(default_factory=dict[str, str])

    @property
    def has_code(self) -> bool:
        """Derived from `[code]`, never declared separately (ADR 0014 §2)."""
        return self.code is not None


PACK_ID = Text(pattern=SNAKE_NAME, what="a pack ID", check=check_pack_id)
VERSION = Text(pattern=SEMVER, what="a semver version")
RANGE = Text(what="a version range")
CODE = InlineRecord(
    PackCode,
    (
        FieldSpec(
            "entry",
            Text(
                pattern=r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*",
                what="`<module>:<function>`",
            ),
            required=True,
        ),
    ),
    what="the code table",
)
FIELDS = (
    FieldSpec("format", Integer(), required=True),
    FieldSpec("id", PACK_ID, required=True),
    FieldSpec("version", VERSION, required=True),
    FieldSpec("title", Text(what="a title"), required=True),
    FieldSpec("description", Text(what="a description")),
    FieldSpec("license", Text(what="an SPDX license expression"), required=True),
    FieldSpec("code", CODE),
)
DOTTED = (DottedSpec("requires", RANGE, key_check=check_pack_id),)


def parse_manifest(text: str, display: Path) -> PackManifest:
    """Parse `pack.toml`. Raises LoadError with every problem found."""
    location = Location(file=display)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise LoadError([Problem(location, f"invalid TOML: {error}")]) from error
    kwargs, errors = parse_fields(data, FIELDS, DOTTED)
    problems = [Problem(Location(file=display, field=key), message) for key, message in errors]
    format_version = kwargs.get("format")
    if isinstance(format_version, int) and not 1 <= format_version <= FORMAT:
        problems.append(
            Problem(
                Location(file=display, field="format"),
                f"format {format_version} is not supported (this pernocta reads 1 to {FORMAT})",
            )
        )
    if problems:
        raise LoadError(problems)
    return PackManifest(**kwargs)


def load_manifest(root: Path, display: Path) -> PackManifest:
    path = root / MANIFEST
    if not path.is_file():
        raise LoadError([Problem(Location(file=display), f"no {MANIFEST} in {root}")])
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise LoadError([Problem(Location(file=display), "not UTF-8")]) from error
    return parse_manifest(text, display)
