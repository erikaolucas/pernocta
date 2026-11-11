"""JSON Schemas for the API's results (ADR 0024 §4), the contract frontends are generated
from.

    python -m pernocta.api.schemas docs/spec/schemas/api/v0

Each result type's JSON form is declared here, next to `results.py`, and the tests check
real results against these schemas, so the two can't drift apart. One file holds them all,
under `$defs`, each with a `title` that names its generated type. They cover what the web
app uses so far; the others come as frontends need them (MCP's output schemas too).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pernocta.api.version import API_VERSION

DRAFT = "https://json-schema.org/draft/2020-12/schema"
FILE = "api.schema.json"

type Schema = dict[str, Any]


def _ref(name: str) -> Schema:
    return {"$ref": f"#/$defs/{name}"}


def _object(title: str | None = None, optional: Schema | None = None, **required: Schema) -> Schema:
    """An object with exactly these properties; `optional` ones may be left out."""
    found: Schema = {"type": "object"}
    if title is not None:
        found["title"] = title
    found["properties"] = {**required, **(optional or {})}
    found["required"] = list(required)
    found["additionalProperties"] = False
    return found


def _result(title: str, **required: Schema) -> Schema:
    """A result: its own properties, and the API version, which a result has at the top
    level and leaves out when it is inside another."""
    return _object(title, optional={"api": _ref("ApiVersion")}, **required)


def _nullable(schema: Schema) -> Schema:
    return {"anyOf": [schema, {"type": "null"}]}


def _array(items: Schema) -> Schema:
    return {"type": "array", "items": items}


STRING: Schema = {"type": "string"}
INTEGER: Schema = {"type": "integer"}
BOOLEAN: Schema = {"type": "boolean"}
STRINGS = _array(STRING)
OBJECT: Schema = {"type": "object"}  # free-form: a record's table, a neighbourhood


DEFS: dict[str, Schema] = {
    "ApiVersion": {"title": "ApiVersion", "const": API_VERSION},
    # ---- references, findings, errors
    "RefObject": _object(
        "RefObject",
        id=STRING,
        record_type=STRING,
        context=STRING,
        path=_nullable(STRING),
    ),
    "Location": _object(
        "Location",
        file=_nullable(STRING),
        line=_nullable(INTEGER),
        record=_nullable(STRING),
        field=_nullable(STRING),
    ),
    "Finding": _object(
        "Finding",
        code=STRING,
        severity={"enum": ["error", "warning", "info"]},
        message=STRING,
        location=_ref("Location"),
    ),
    "Problem": _object("Problem", location=_ref("Location"), message=STRING),
    "ApiError": _result(
        "ApiError",
        error={
            "title": "ErrorBody",
            "type": "object",
            "properties": {"type": STRING, "message": STRING},
            "required": ["type", "message"],
        },
    ),
    "Counts": _object("Counts", error=INTEGER, warning=INTEGER, info=INTEGER),
    "ListItem": _object(
        "ListItem",
        optional={
            "name": STRING,
            "title": STRING,
            "owner": _nullable(STRING),
            "description": STRING,
        },
        id=STRING,
        record_type=STRING,
        context=STRING,
        path=_nullable(STRING),
    ),
    # ---- results
    "CheckResult": _result("CheckResult", findings=_array(_ref("Finding")), counts=_ref("Counts")),
    "GetResult": _result(
        "GetResult",
        ref=_ref("RefObject"),
        record=OBJECT,
        neighbourhood=OBJECT,
        findings=_array(_ref("Finding")),
    ),
    "ListResult": _result("ListResult", items=_array(_ref("ListItem")), next=_nullable(STRING)),
    "NewRequirementResult": _result("NewRequirementResult", id=STRING, file=STRING),
    "ResolveResult": _result(
        "ResolveResult",
        ref=_nullable(STRING),
        id=STRING,
        record_type=STRING,
        context=STRING,
        path=_nullable(STRING),
    ),
    "RevisionResult": _result(
        "RevisionResult",
        revision=INTEGER,
        loadable=BOOLEAN,
        files=STRINGS,
        added=_array(_ref("RefObject")),
        changed=_array(_ref("RefObject")),
        removed=_array(_ref("RefObject")),
        findings_added=_array(_ref("Finding")),
        findings_resolved=_array(_ref("Finding")),
        problems=_array(_ref("Problem")),
    ),
    "ChangesResult": _result(
        "ChangesResult",
        current=INTEGER,
        reset=BOOLEAN,
        revisions=_array(_ref("RevisionResult")),
    ),
    "WriteResult": _result(
        "WriteResult",
        revision=_nullable(INTEGER),
        created=_array(_ref("RefObject")),
        updated=_array(_ref("RefObject")),
        removed=_array(_ref("RefObject")),
        files=STRINGS,
        findings_added=_array(_ref("Finding")),
        findings_resolved=_array(_ref("Finding")),
    ),
}


def schema() -> Schema:
    """Every result, as one schema: any of them, each named by its `title`."""
    return {
        "$schema": DRAFT,
        "$id": f"urn:pernocta:schema:api:v{API_VERSION}",
        "title": "Api",
        "description": "pernocta's API results, version 0 (docs/spec/api.md).",
        "anyOf": [_ref(name) for name in DEFS if name != "ApiVersion"],
        "$defs": DEFS,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m pernocta.api.schemas <output directory>", file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    (out / FILE).write_text(json.dumps(schema(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out / FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
