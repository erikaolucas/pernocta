"""The API's result schemas against real results."""

from __future__ import annotations

from typing import Any

import jsonschema
import pytest

from pernocta import api
from pernocta.api import operations, schemas
from pernocta.operations.authoring.work import create
from pernocta.operations.check.work import check
from pernocta.operations.context.work import context_for_change
from tests.support import PERSON


def _valid(name: str, value: Any) -> None:
    schema = {"$ref": f"#/$defs/{name}", "$defs": dict(operations.definitions())}
    jsonschema.validate(value, schema, cls=jsonschema.Draft202012Validator)


def test_the_schema_is_valid() -> None:
    jsonschema.Draft202012Validator.check_schema(schemas.schema())


def test_results_match_their_schemas(example: api.Session) -> None:
    _valid("ResolveResult", example.resolve("quakelog").to_json())
    _valid("CheckResult", check(example).to_json())
    _valid("CheckResult", check(example, stats=True).to_json())
    for ref in ("quakelog.sync", "T-5WQX2E9N", "custom:E-6Q2CA7KX", "kind:c4.component"):
        _valid("GetResult", example.get(ref).to_json())
    _valid("GetResult", example.get("R-EY9YGQ5V").to_json())
    for record_type in ("element", "requirement", "kind", "instance"):
        _valid("ListResult", example.list(record_type, limit=3).to_json())
    _valid("ListResult", example.list("element", query="SYNC").to_json())
    for ref in ("quakelog.sync", "R-EY9YGQ5V", "view:context"):
        _valid("ContextResult", context_for_change(example, ref).to_json())
    _valid("ContextResult", context_for_change(example, "view:context", 4000).to_json())
    _valid("RevisionResult", example.revision().to_json())
    written = create(example, "element", {"name": "a", "parent": "quakelog"}, actor=PERSON)
    _valid("WriteResult", written.to_json())
    _valid("ChangesResult", example.changes(1).to_json())
    with pytest.raises(api.UnknownReference) as raised:
        example.get("nowhere")
    _valid("ApiError", raised.value.to_json())
