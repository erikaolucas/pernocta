from __future__ import annotations

import json
import tomllib
from typing import Any

import jsonschema
from conftest import EXAMPLE, REPO

from pernocta.store.jsonschema import render_schemas
from pernocta.store.specs import RECORD_SPECS

SCHEMAS = REPO / "docs" / "spec" / "schemas" / "v1"


def test_committed_schemas_match_the_specifications() -> None:
    """Regenerate with: uv run python -m pernocta.store.jsonschema docs/spec/schemas/v1"""
    committed = {
        path.name: path.read_text(encoding="utf-8") for path in SCHEMAS.glob("*.schema.json")
    }
    assert committed == render_schemas()


def test_example_files_validate_against_their_schemas() -> None:
    for spec in RECORD_SPECS:
        path = EXAMPLE / "model" / f"{spec.stem}.toml"
        schema = json.loads((SCHEMAS / f"{spec.stem}.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(tomllib.loads(path.read_text(encoding="utf-8")), schema)


def test_schemas_reject_what_the_loader_rejects() -> None:
    schema = json.loads((SCHEMAS / "ports.schema.json").read_text(encoding="utf-8"))
    bad = {
        "port": [
            {
                "id": "P-AAAAAAAA",
                "element": "E-AAAAAAAA",
                "name": "Bad",
                "protocol": {"exact": "x", "may": "y"},
            }
        ]
    }
    validator: Any = jsonschema.Draft202012Validator(schema)
    messages = sorted(e.message for e in validator.iter_errors(bad))
    assert len(messages) == 2
    assert messages[0].startswith("'Bad' does not match")
    assert "should not be valid" in messages[1]  # exact combined with may
    with_unknown = {
        "port": [{"id": "P-AAAAAAAA", "element": "E-AAAAAAAA", "name": "p", "colour": 1}]
    }
    assert not validator.is_valid(with_unknown)
