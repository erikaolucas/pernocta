"""JSON Schemas for parsed model files, generated from the record specifications.

    python -m pernocta.store.jsonschema docs/spec/schemas/v1

The schemas validate *parsed* data (what `tomllib` returns), whatever the file syntax.
Rules that need code, such as reference integrity or the binding grammar, are checked by
the loader only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pernocta.model import names
from pernocta.store.specs import RECORD_SPECS, RecordSpec

DRAFT = "https://json-schema.org/draft/2020-12/schema"


def record_schema(spec: RecordSpec) -> dict[str, Any]:
    properties: dict[str, Any] = {f.key: f.codec.json_schema() for f in spec.fields}
    for dotted in spec.dotted:
        table: dict[str, Any] = {
            "type": "object",
            "additionalProperties": dotted.codec.json_schema(),
        }
        if dotted.key_check is not None:
            table["propertyNames"] = {"pattern": f"^(?:{names.REGISTRY_NAME})$"}
        properties[dotted.key] = table
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "required": [f.key for f in spec.fields if f.required],
        "additionalProperties": False,
    }
    if spec.type == "type":
        schema["oneOf"] = [{"required": ["refines"]}, {"required": ["definition"]}]
    return schema


def file_schema(spec: RecordSpec) -> dict[str, Any]:
    return {
        "$schema": DRAFT,
        "$id": f"urn:pernocta:schema:v1:{spec.stem}",
        "title": f"pernocta model file {spec.stem}.toml (format 1)",
        "type": "object",
        "properties": {spec.type: {"type": "array", "items": {"$ref": "#/$defs/record"}}},
        "additionalProperties": False,
        "$defs": {"record": record_schema(spec)},
    }


def render_schemas() -> dict[str, str]:
    """File name → JSON text, deterministic."""
    return {
        f"{spec.stem}.schema.json": json.dumps(file_schema(spec), indent=2, ensure_ascii=False)
        + "\n"
        for spec in RECORD_SPECS
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m pernocta.store.jsonschema OUTPUT_DIR", file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for name, text in render_schemas().items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
