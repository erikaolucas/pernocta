"""JSON Schemas for parsed model files, generated from the record specifications.

    python -m pernocta.store.jsonschema docs/spec/schemas

The schemas validate *parsed* data (what `tomllib` returns), whatever the file syntax.
Rules that need code, such as reference integrity or the binding grammar, are checked by
the loader only. Each schema's `$id` names the format version (ADR 0035).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pernocta.format_version import VERSION
from pernocta.model import names
from pernocta.store import manifest
from pernocta.store.codecs import DottedSpec, FieldSpec
from pernocta.store.specs import RECORD_SPECS, RecordSpec

DRAFT = "https://json-schema.org/draft/2020-12/schema"


def table_schema(
    fields: tuple[FieldSpec, ...], dotted: tuple[DottedSpec, ...], key_pattern: str
) -> dict[str, Any]:
    properties: dict[str, Any] = {f.key: f.codec.json_schema() for f in fields}
    for spec in dotted:
        table: dict[str, Any] = {"type": "object", "additionalProperties": spec.codec.json_schema()}
        if spec.key_check is not None:
            table["propertyNames"] = {"pattern": f"^(?:{key_pattern})$"}
        properties[spec.key] = table
    return {
        "type": "object",
        "properties": properties,
        "required": [f.key for f in fields if f.required],
        "additionalProperties": False,
    }


def record_schema(spec: RecordSpec) -> dict[str, Any]:
    schema = table_schema(spec.fields, spec.dotted, names.REGISTRY_NAME)
    if spec.type == "type":
        schema["not"] = {"required": ["refines", "definition"]}  # abstract or alias
    return schema


def file_schema(spec: RecordSpec) -> dict[str, Any]:
    return {
        "$schema": DRAFT,
        "$id": f"urn:pernocta:schema:{VERSION}:{spec.stem}",
        "title": f"pernocta model file {spec.stem}.toml (format {VERSION})",
        "type": "object",
        "properties": {
            "format": {"const": VERSION},
            spec.type: {"type": "array", "items": {"$ref": "#/$defs/record"}},
        },
        "required": ["format"],
        "additionalProperties": False,
        "$defs": {"record": record_schema(spec)},
    }


def manifest_schema() -> dict[str, Any]:
    return {
        "$schema": DRAFT,
        "$id": f"urn:pernocta:schema:{VERSION}:pack",
        "title": f"pernocta pack manifest {manifest.MANIFEST} (format {VERSION})",
        **table_schema(manifest.FIELDS, manifest.DOTTED, names.SNAKE_NAME),
    }


def render_schemas() -> dict[str, str]:
    """File name → JSON text, deterministic."""
    schemas = {f"{spec.stem}.schema.json": file_schema(spec) for spec in RECORD_SPECS}
    schemas["pack.schema.json"] = manifest_schema()
    return {
        name: json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
        for name, schema in schemas.items()
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m pernocta.store.jsonschema OUTPUT_DIR", file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    rendered = render_schemas()
    for name, text in rendered.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    for stale in sorted(out.glob("*.schema.json")):
        if stale.name not in rendered:
            stale.unlink()  # a record type that no longer exists
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
