"""The MCP server's tools (ADR 0028 §1, api.md §8): each one is an API operation, with an
input schema written here, an output schema from the API's generated result schemas
(`pernocta.api.schemas`), and the same text the CLI prints.

Pure: nothing here knows the SDK, so tools are tested by calling them on a session.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from pernocta import text
from pernocta.api import schemas
from pernocta.api.errors import UsageError
from pernocta.api.names import NAME_TYPES
from pernocta.api.results import CheckResult, GetResult, ListResult, Result
from pernocta.api.session import SPECS, Session

type Json = dict[str, Any]
type Arguments = Mapping[str, object]


@dataclass(frozen=True)
class Param:
    """One argument: its JSON Schema, whether it is required, and its check."""

    schema: Json
    check: Callable[[str, object], object]
    required: bool = False


def _text(name: str, value: object) -> str:
    if not isinstance(value, str):
        raise UsageError(f"`{name}` is a string")
    return value


def _texts(name: str, value: object) -> list[str]:
    if not isinstance(value, list) or not all(
        isinstance(v, str) for v in cast(list[object], value)
    ):
        raise UsageError(f"`{name}` is a list of strings")
    return cast(list[str], value)


def _count(minimum: int, maximum: int | None = None) -> Callable[[str, object], int]:
    def check(name: str, value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise UsageError(f"`{name}` is an integer")
        if value < minimum or (maximum is not None and value > maximum):
            top = f" to {maximum}" if maximum is not None else " or more"
            raise UsageError(f"`{name}` is {minimum}{top}")
        return value

    return check


def _choice(choices: tuple[str, ...]) -> Callable[[str, object], str]:
    def check(name: str, value: object) -> str:
        if value not in choices:
            raise UsageError(f"`{name}` is one of {', '.join(choices)}")
        return cast(str, value)

    return check


STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
RECORD_TYPES = (*SPECS, "requirement", *NAME_TYPES)
REFERENCE = (
    "An ID (E-, P-, C-, I-, T-, V-, R-; any case), an element path (`quakelog.sync`), a port "
    "path (`quakelog.sync:fetch`), a template record (`custom:E-…`, `<pack>:E-…`), "
    "`view:<name>`, or a registry name (`kind:<name>`, `type:<name>`, `domain:<name>`)."
)


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    params: Mapping[str, Param]
    result: str  # its schema in `pernocta.api.schemas.DEFS`
    run: Callable[[Session, Json], Result]
    lines: Callable[[Result, text.FindingLine], list[str]]
    read_only: bool = True
    defaults: Mapping[str, object] = field(default_factory=dict[str, object])

    def input_schema(self) -> Json:
        properties = {name: param.schema for name, param in self.params.items()}
        required = [name for name, param in self.params.items() if param.required]
        found: Json = {"type": "object", "properties": properties, "additionalProperties": False}
        if required:
            found["required"] = required
        return found

    def output_schema(self) -> Json:
        """The result's schema, with the definitions it refers to, and nothing else."""
        defs = schemas.DEFS
        needed: dict[str, Json] = {}
        pending = [self.result]
        while pending:
            name = pending.pop()
            if name in needed:
                continue
            needed[name] = defs[name]
            pending.extend(_refs(defs[name]))
        top = dict(needed.pop(self.result))
        top["$defs"] = dict(sorted(needed.items()))
        return top

    def call(self, session: Session, arguments: Arguments) -> Result:
        """Check the arguments, then run the operation. Raises UsageError for bad ones."""
        unknown = sorted(set(arguments) - set(self.params))
        if unknown:
            takes = ", ".join(self.params) or "no arguments"
            raise UsageError(f"{self.name} takes {takes}, not {', '.join(unknown)}")
        missing = [n for n, p in self.params.items() if p.required and n not in arguments]
        if missing:
            raise UsageError(f"{self.name} needs {', '.join(missing)}")
        checked: Json = dict(self.defaults)
        for name, value in arguments.items():
            if value is not None:
                checked[name] = self.params[name].check(name, value)
        return self.run(session, checked)


def _refs(schema: object) -> list[str]:
    """The `$defs` names a schema refers to."""
    found: list[str] = []
    if isinstance(schema, dict):
        for key, value in cast(dict[str, object], schema).items():
            if key == "$ref" and isinstance(value, str) and value.startswith("#/$defs/"):
                found.append(value.removeprefix("#/$defs/"))
            else:
                found += _refs(value)
    elif isinstance(schema, list):
        for item in cast(list[object], schema):
            found += _refs(item)
    return found


def _get(session: Session, a: Json) -> Result:
    return session.get(a["ref"], a["depth"])


def _list(session: Session, a: Json) -> Result:
    return session.list(a["record_type"], a["context"], a.get("cursor"), a["limit"], a.get("query"))


def _check(session: Session, a: Json) -> Result:
    return session.check(a.get("refs", ()), a.get("select", ()), a.get("ignore", ()))


TOOLS: tuple[Tool, ...] = (
    Tool(
        name="get",
        title="Get a record",
        description=(
            "One record of the project's structure or requirements, with its neighbourhood "
            "and the findings on it: for an element, its parent, children, ports and their "
            "connections, the requirements it satisfies, where its code is (files and line "
            "ranges), the templates it follows and the invariants that name it. Use it to "
            "understand a part of the system before changing its code."
        ),
        params={
            "ref": Param({**STRING, "description": REFERENCE}, _text, required=True),
            "depth": Param(
                {
                    "type": "integer",
                    "minimum": 0,
                    "default": 1,
                    "description": "0: the record alone. 1: its neighbourhood. Each step more "
                    "nests an element's children one level deeper.",
                },
                _count(0),
            ),
        },
        result="GetResult",
        run=_get,
        lines=lambda r, f: text.get_lines(cast(GetResult, r), f),
        defaults={"depth": 1},
    ),
    Tool(
        name="list",
        title="List records",
        description=(
            "Records of one type, sorted by ID, a page at a time, optionally only those whose "
            "ID, name, path, title or description contains `query`. Use it to find an "
            "element, a requirement or a kind by name."
        ),
        params={
            "record_type": Param(
                {"enum": list(RECORD_TYPES), "description": "What to list."},
                _choice(RECORD_TYPES),
                required=True,
            ),
            "query": Param(
                {**STRING, "description": "Keep records containing this text, ignoring case."},
                _text,
            ),
            "context": Param(
                {
                    **STRING,
                    "default": "model",
                    "description": "`model`, or a template context: `custom` for the "
                    "project's templates, or a pack's ID.",
                },
                _text,
            ),
            "cursor": Param(
                {**STRING, "description": "Where to start: a previous result's `next`."}, _text
            ),
            "limit": Param(
                {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
                _count(1, 500),
            ),
        },
        result="ListResult",
        run=_list,
        lines=lambda r, f: text.list_lines(cast(ListResult, r)),
        defaults={"context": "model", "limit": 100},
    ),
    Tool(
        name="check",
        title="Check the project",
        description=(
            "Findings: where the code and the model disagree (a binding to code that doesn't "
            "exist, code no element covers), broken references, records that don't conform "
            "to their templates, violated invariants, and type mismatches across connections. "
            "Graded: an error is definite, a warning possible, info an open question. Scope "
            "it to records with `refs` (an element covers its descendants, ports and "
            "connections), or to finding codes with `select` and `ignore`. Run it after "
            "changing code or structure."
        ),
        params={
            "refs": Param(
                {**STRINGS, "description": "Only findings on these records. " + REFERENCE},
                _texts,
            ),
            "select": Param(
                {**STRINGS, "description": "Only these finding codes (`D1`, `G10`, …)."}, _texts
            ),
            "ignore": Param({**STRINGS, "description": "Leave out these finding codes."}, _texts),
        },
        result="CheckResult",
        run=_check,
        lines=lambda r, f: text.check_lines(cast(CheckResult, r), f),
    ),
)
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}
