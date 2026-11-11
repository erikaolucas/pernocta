"""The API's result schemas against real results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from conftest import REPO, copy_example

from pernocta import api
from pernocta.api import schemas

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


def _valid(name: str, value: Any) -> None:
    schema = {"$ref": f"#/$defs/{name}", "$defs": schemas.DEFS}
    jsonschema.validate(value, schema, cls=jsonschema.Draft202012Validator)


def test_the_schema_file_is_current() -> None:
    written = REPO / "docs" / "spec" / "schemas" / "api" / "v0" / schemas.FILE
    assert json.loads(written.read_text(encoding="utf-8")) == schemas.schema(), (
        "run: uv run python -m pernocta.api.schemas docs/spec/schemas/api/v0"
    )
    jsonschema.Draft202012Validator.check_schema(schemas.schema())


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    session.lock(PERSON)
    return session


def test_results_match_their_schemas(session: api.Session) -> None:
    _valid("ResolveResult", session.resolve("quakelog").to_json())
    _valid("RevisionResult", session.revision().to_json())
    written = session.create("element", {"name": "a", "parent": "quakelog"}, actor=PERSON)
    _valid("WriteResult", written.to_json())
    _valid("ChangesResult", session.changes(1).to_json())
    with pytest.raises(api.UnknownReference) as raised:
        session.get("nowhere")
    _valid("ApiError", raised.value.to_json())
