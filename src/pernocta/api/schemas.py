"""JSON Schemas for the API's results (ADR 0024 §4), the contract frontends are generated
from.

    python -m pernocta.api.schemas > api.schema.json

Each result type's JSON form is declared here, next to `results.py`, and the tests check
real results against these schemas, so the two can't drift apart. `schema()` holds them
all, under `$defs`, each with a `title` that names its generated type. Registered
operations add their own (`pernocta.api.operations`, ADR 0034 §4), built with `result`,
`obj`, `array`, `nullable`, `ref` and the constants here. The schema is made from what is
registered and not committed (ADR 0034 §4); publishing it is a separate concern.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from pernocta.api.version import API_VERSION

DRAFT = "https://json-schema.org/draft/2020-12/schema"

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


def _object_of(title: str, required: dict[str, Schema]) -> Schema:
    """`_object`, for fields whose names clash with its parameters (`title`)."""
    return {
        "type": "object",
        "title": title,
        "properties": dict(required),
        "required": list(required),
        "additionalProperties": False,
    }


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
    "Revision": _object("Revision", rev=STRING, commit=STRING),
    "GetResult": _object(
        "GetResult",
        optional={"api": _ref("ApiVersion"), "revision": _ref("Revision")},
        ref=_ref("RefObject"),
        record=OBJECT,
        neighbourhood=OBJECT,
        findings=_array(_ref("Finding")),
    ),
    "ListResult": _result("ListResult", items=_array(_ref("ListItem")), next=_nullable(STRING)),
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
    # ---- two states compared (ADR 0029 §2), and coupling (ADR 0034 §7)
    "Coupling": _object(
        "Coupling",
        optional={"undeclared": INTEGER},
        elements=INTEGER,
        edges=INTEGER,
        reachable_pairs=INTEGER,
        propagation_cost=_nullable({"type": "number"}),
        cycles=_array(_array(_ref("RefObject"))),
        siblings=_array(
            _object("SiblingEdges", parent=_nullable(_ref("RefObject")), edges=INTEGER)
        ),
    ),
    "FieldChange": _object("FieldChange", field=STRING, before={}, after={}),
    "RecordChange": _object(
        "RecordChange",
        optional={"body": BOOLEAN},
        ref=_ref("RefObject"),
        fields=_array(_ref("FieldChange")),
    ),
    "LifecycleChange": _object(
        "LifecycleChange", ref=_ref("RefObject"), before=_nullable(STRING), after=_nullable(STRING)
    ),
    "EdgeChange": _object_of(
        "EdgeChange",
        {
            "connection": _nullable(_ref("RefObject")),
            "from": _ref("RefObject"),
            "to": _ref("RefObject"),
            "pairs": INTEGER,
        },
    ),
    "CouplingChange": _object(
        "CouplingChange",
        before=_nullable(_ref("Coupling")),
        after=_nullable(_ref("Coupling")),
        edges_added=_array(_ref("EdgeChange")),
        edges_removed=_array(_ref("EdgeChange")),
        cycles_formed=_array(_array(_ref("RefObject"))),
        cycles_broken=_array(_array(_ref("RefObject"))),
    ),
    "Unit": _object("Unit", file=STRING, symbol=_nullable(STRING)),
    "Scope": _object(
        "Scope",
        elements=_array(
            _object("ScopeChange", ref=_ref("RefObject"), files=STRINGS),
        ),
        unmapped=STRINGS,
    ),
    "BindingChange": _object(
        "BindingChange",
        ref=_ref("RefObject"),
        binding=STRING,
        before=_nullable(STRING),
        after=_nullable(STRING),
        added=_array(_ref("Unit")),
        removed=_array(_ref("Unit")),
    ),
    "Satisfier": _object("Satisfier", ref=_ref("RefObject"), section=_nullable(STRING)),
    "CoverageChange": _object(
        "CoverageChange",
        ref=_ref("RefObject"),
        satisfied_by_added=_array(_ref("Satisfier")),
        satisfied_by_removed=_array(_ref("Satisfier")),
        sections_added=STRINGS,
        sections_removed=STRINGS,
    ),
    "InvariantChange": _object(
        "InvariantChange",
        ref=_ref("RefObject"),
        kind=STRING,
        before=_nullable({"enum": ["holds", "possibly violated", "violated"]}),
        after=_nullable({"enum": ["holds", "possibly violated", "violated"]}),
        edges_added=_array(_ref("RefObject")),
        edges_removed=_array(_ref("RefObject")),
    ),
    "Comparison": _object(
        "Comparison",
        records=_object(
            "ComparedRecords",
            added=_array(_ref("RefObject")),
            changed=_array(_ref("RecordChange")),
            removed=_array(_ref("RefObject")),
        ),
        lifecycle=_array(_ref("LifecycleChange")),
        findings=_object(
            "ComparedFindings",
            added=_array(_ref("Finding")),
            resolved=_array(_ref("Finding")),
        ),
        coupling=_ref("CouplingChange"),
        extracted=_ref("CouplingChange"),
        scope=_ref("Scope"),
        bindings=_array(_ref("BindingChange")),
        requirements=_array(_ref("CoverageChange")),
        invariants=_array(_ref("InvariantChange")),
    ),
}


# For operation slices declaring their results' schemas.
result = _result
obj = _object
obj_of = _object_of
array = _array
nullable = _nullable
ref = _ref


def schema() -> Schema:
    """Every result, as one schema: any of them, each named by its `title`, with those
    registered operations add."""
    from pernocta.api.operations import definitions

    defs = definitions()
    return {
        "$schema": DRAFT,
        "$id": f"urn:pernocta:schema:api:v{API_VERSION}",
        "title": "Api",
        "description": f"pernocta's API results, version {API_VERSION} (docs/spec/api.md).",
        "anyOf": [_ref(name) for name in defs if name != "ApiVersion"],
        "$defs": dict(defs),
    }


def main(argv: list[str]) -> int:
    if argv:
        print("usage: python -m pernocta.api.schemas", file=sys.stderr)
        return 2
    print(json.dumps(schema(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
