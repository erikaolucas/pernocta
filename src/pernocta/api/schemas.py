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
    level and leaves out when it is inside another (`EnterResult.write`)."""
    return _object(title, optional={"api": _ref("ApiVersion")}, **required)


def _nullable(schema: Schema) -> Schema:
    return {"anyOf": [schema, {"type": "null"}]}


def _array(items: Schema) -> Schema:
    return {"type": "array", "items": items}


def _pair(items: Schema) -> Schema:
    return {"type": "array", "items": items, "minItems": 2, "maxItems": 2}


STRING: Schema = {"type": "string"}
INTEGER: Schema = {"type": "integer"}
BOOLEAN: Schema = {"type": "boolean"}
STRINGS = _array(STRING)
MODE: Schema = {"enum": ["centered", "focused"]}
SEVERITIES: Schema = _object(optional={s: INTEGER for s in ("error", "warning", "info")})


def _keyed(item: str, key: Schema) -> Schema:
    """One part of a scene difference: items set, keys removed, and the order if it changed."""
    return _object(
        f"{item}Changes",
        optional={"order": _array(key)},
        set=_array(_ref(item)),
        remove=_array(key),
    )


def _scene_parts() -> dict[str, Schema]:
    return {
        "boxes": _array(_ref("Box")),
        "regions": _array(_ref("Region")),
        "outlines": _array(_ref("Outline")),
        "ports": _array(_ref("ScenePort")),
        "edges": _array(_ref("Edge")),
        "fallbacks": _array(_ref("Fallback")),
        "problems": STRINGS,
        "metrics": _ref("Metrics"),
        "names": {"type": "object", "additionalProperties": STRING},
        "style": _ref("Style"),
    }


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
    # ---- results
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
    "EnterResult": _result(
        "EnterResult",
        view=_ref("RefObject"),
        created=BOOLEAN,
        write=_nullable(_ref("WriteResult")),
    ),
    "FollowResult": _result(
        "FollowResult",
        view=_nullable(_ref("RefObject")),
        enter=_nullable(_ref("RefObject")),
        reveal=_array(_ref("RefObject")),
        highlight=_array(_ref("RefObject")),
        same=BOOLEAN,
    ),
    "SceneResult": _result("SceneResult", scene=_ref("Scene")),
    # ---- scenes (ADR 0021 §7, api.md §4.15)
    "Point": _object("Point", x=INTEGER, y=INTEGER),
    "Rect": _object("Rect", x=INTEGER, y=INTEGER, width=INTEGER, height=INTEGER),
    "Badges": _object(
        "Badges",
        optional={
            "findings": SEVERITIES,
            "lifecycle_status": STRING,
            "templates": STRINGS,
            "requirements": INTEGER,
            "elsewhere": STRINGS,
            "also_in": STRINGS,
        },
    ),
    "Box": _object(
        "Box",
        element=STRING,
        label=STRING,
        rect=_ref("Rect"),
        stored=_nullable(_ref("Rect")),
        kinds=STRINGS,
        icon=_nullable(STRING),
        frame=BOOLEAN,
        collapsed=BOOLEAN,
        provisional=BOOLEAN,
        grown=BOOLEAN,
        revealed=BOOLEAN,
        badges=_ref("Badges"),
    ),
    "Region": _object("Region", boxes=_pair(STRING), rect=_ref("Rect"), elements=STRINGS),
    "Outline": _object("Outline", instance=STRING, rects=_array(_ref("Rect"))),
    "ScenePort": _object(
        "ScenePort",
        port=STRING,
        element=STRING,
        side={"enum": ["left", "right", "top", "bottom"]},
        point=_ref("Point"),
        direction={"enum": ["produces", "consumes"]},
    ),
    "Edge": _object(
        "Edge",
        connections=STRINGS,
        count=INTEGER,
        from_port=_nullable(STRING),
        to_port=_nullable(STRING),
        kinds=STRINGS,
        route=_array(_ref("Point")),
        dotted=_nullable(_pair(INTEGER)),
        end=_nullable(
            _object("EdgeEnd", point=_ref("Point"), element=_nullable(STRING)),
        ),
    ),
    "Fallback": _object("Fallback", element=STRING, drawn_in=STRING, linked_from=STRINGS),
    "Metrics": _object(
        "Metrics",
        directed=STRINGS,
        **{
            name: INTEGER
            for name in (
                "crossings",
                "bends",
                "target_length",
                "longest",
                "shortest",
                "length_outliers",
                "area",
                "violations",
                "provisional",
                "grown",
                "pushed",
                "fallbacks",
            )
        },
    ),
    "Style": _object(
        "Style",
        grid=INTEGER,
        font=STRING,
        label_size=INTEGER,
        header=INTEGER,
        padding=INTEGER,
        icon=INTEGER,
    ),
    "ViewOf": _object("ViewOf", element=STRING, path=STRING),
    "Scene": _object(
        "Scene",
        view=STRING,
        name=STRING,
        of=_nullable(_ref("ViewOf")),
        mode=MODE,
        revision=_nullable(INTEGER),
        **_scene_parts(),
    ),
    # ---- events (api.md §9)
    "SceneDifference": _object(
        "SceneDifference",
        optional={"api": _ref("ApiVersion")},
        view=STRING,
        revision=_nullable(INTEGER),
        mode=MODE,
        full=BOOLEAN,
        boxes=_keyed("Box", STRING),
        regions=_keyed("Region", _pair(STRING)),
        outlines=_keyed("Outline", STRING),
        ports=_keyed("ScenePort", STRING),
        edges=_keyed("Edge", STRINGS),
        name=STRING,
        of=_nullable(_ref("ViewOf")),
        fallbacks=_array(_ref("Fallback")),
        problems=STRINGS,
        metrics=_ref("Metrics"),
        names={"type": "object", "additionalProperties": STRING},
        style=_ref("Style"),
    ),
    "SceneRemoved": _object("SceneRemoved", view=STRING, removed={"const": True}),
    "RevisionReset": _result("RevisionReset", reset={"const": True}, current=INTEGER),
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
