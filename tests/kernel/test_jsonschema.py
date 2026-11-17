from __future__ import annotations

import json
import tomllib
from typing import Any

import jsonschema

from pernocta.format_version import VERSION
from pernocta.store.jsonschema import render_schemas
from pernocta.store.specs import MODEL_SPECS, PACK_SPECS, TEMPLATE_SPECS
from tests.support import EXAMPLE, REPO

SCHEMAS = REPO / "docs" / "spec" / "schemas"
TESTKIT = REPO / "tests" / "packs" / "testkit" / "0.1.0"


def _schema(name: str) -> dict[str, Any]:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    return schema


def test_committed_schemas_match_the_specifications() -> None:
    """Regenerate with: uv run python -m pernocta.store.jsonschema docs/spec/schemas"""
    committed = {
        path.name: path.read_text(encoding="utf-8") for path in SCHEMAS.glob("*.schema.json")
    }
    assert committed == render_schemas()


def test_example_files_validate_against_their_schemas() -> None:
    # Template files use the model's schemas (ADR 0017 §1).
    for pattern, specs in (("model/{}.toml", MODEL_SPECS), ("templates/*/{}.toml", TEMPLATE_SPECS)):
        for spec in specs:
            for path in sorted(EXAMPLE.glob(pattern.format(spec.stem))):
                schema = json.loads(
                    (SCHEMAS / f"{spec.stem}.schema.json").read_text(encoding="utf-8")
                )
                jsonschema.Draft202012Validator.check_schema(schema)
                jsonschema.validate(tomllib.loads(path.read_text(encoding="utf-8")), schema)


def test_schemas_reject_what_the_loader_rejects() -> None:
    schema = json.loads((SCHEMAS / "ports.schema.json").read_text(encoding="utf-8"))
    bad = {
        "format": VERSION,
        "port": [
            {
                "id": "P-AAAAAAAA",
                "element": "E-AAAAAAAA",
                "name": "Bad",
                "direction": "produces",
                "type": {"exact": "x", "may": "y"},
            }
        ],
    }
    validator: Any = jsonschema.Draft202012Validator(schema)
    messages = sorted(e.message for e in validator.iter_errors(bad))
    assert len(messages) == 2
    assert messages[0].startswith("'Bad' does not match")
    assert "should not be valid" in messages[1]  # exact combined with may
    with_unknown = {
        "format": VERSION,
        "port": [
            {
                "id": "P-AAAAAAAA",
                "element": "E-AAAAAAAA",
                "name": "p",
                "direction": "produces",
                "colour": 1,
            }
        ],
    }
    assert not validator.is_valid(with_unknown)
    without_direction = {
        "format": VERSION,
        "port": [{"id": "P-AAAAAAAA", "element": "E-AAAAAAAA", "name": "p"}],
    }
    assert not validator.is_valid(without_direction)
    assert not validator.is_valid({"port": []})  # no format version (ADR 0035)


def test_pack_files_validate_against_their_schemas() -> None:
    manifest = tomllib.loads((TESTKIT / "pack.toml").read_text(encoding="utf-8"))
    jsonschema.validate(manifest, _schema("pack.schema.json"))
    for spec in PACK_SPECS:
        data = tomllib.loads((TESTKIT / f"{spec.stem}.toml").read_text(encoding="utf-8"))
        jsonschema.validate(data, _schema(f"{spec.stem}.schema.json"))
    for spec in TEMPLATE_SPECS:
        for path in sorted(TESTKIT.glob(f"templates/*/{spec.stem}.toml")):
            jsonschema.validate(
                tomllib.loads(path.read_text(encoding="utf-8")), _schema(f"{spec.stem}.schema.json")
            )
    validator: Any = jsonschema.Draft202012Validator(_schema("pack.schema.json"))
    assert not validator.is_valid({**manifest, "requires": {"Bad": "*"}})
    assert not validator.is_valid({**manifest, "version": "1.0"})
