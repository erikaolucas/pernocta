"""The MCP server's tools (ADR 0028 §1, api.md §8): each one is an API operation, with an
input schema written here, an output schema from the API's generated result schemas
(`pernocta.api.schemas`), and the same text the CLI prints.

Writes are an agent's: the actor is the client's name, with the model if the agent says
it. An element's `lifecycle_status` is what the agent gives, and unstated otherwise.

Pure: nothing here knows the SDK, so tools are tested by calling them on a session.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from pernocta import text
from pernocta.api import LIFECYCLE, REQUIREMENT_KINDS, schemas
from pernocta.api.errors import UsageError
from pernocta.api.names import NAME_TYPES
from pernocta.api.results import (
    CheckResult,
    ContextResult,
    GetResult,
    ListResult,
    NewRequirementResult,
    Result,
    WriteResult,
)
from pernocta.api.session import SPECS, Actor, Session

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


def _flag(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        raise UsageError(f"`{name}` is true or false")
    return value


def _table(name: str, value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise UsageError(f"`{name}` is an object")
    return cast(dict[str, object], value)


def _pairs(name: str, value: object) -> dict[str, str]:
    table = _table(name, value)
    if not all(isinstance(v, str) for v in table.values()):
        raise UsageError(f"`{name}` maps names to strings")
    return cast(dict[str, str], table)


def _choice(choices: tuple[str, ...]) -> Callable[[str, object], str]:
    def check(name: str, value: object) -> str:
        if value not in choices:
            raise UsageError(f"`{name}` is one of {', '.join(choices)}")
        return cast(str, value)

    return check


STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
RECORD_TYPES = (*SPECS, "requirement", *NAME_TYPES)
WRITABLE = ("element", "port", "connection", "invariant", "instance", "view", "kind", "type")
MODEL = Param(
    {
        **STRING,
        "description": "The model you are, recorded with the change as who wrote it "
        "(`claude-opus-5-5`, for example).",
    },
    _text,
)
CONTEXT_WRITE = Param(
    {
        **STRING,
        "default": "model",
        "description": "`model`, or `custom` for the project's templates. A new top-level "
        "element or instance of the templates goes in one template: `custom:<template>`.",
    },
    _text,
)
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
    run: Callable[[Session, Json, Actor], Result]
    lines: Callable[[Result, text.FindingLine, Path, Path], list[str]]  # pernocta/, here
    read_only: bool = True
    destructive: bool = False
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

    def call(self, session: Session, arguments: Arguments, client: str | None = None) -> Result:
        """Check the arguments, then run the operation as the agent `client` names (the MCP
        client's name). Raises UsageError for bad ones."""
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
        actor = Actor("agent", client or "unknown", checked.pop("model", None))
        return self.run(session, checked, actor)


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


def _get(session: Session, a: Json, _: Actor) -> Result:
    return session.get(a["ref"], a["depth"])


def _list(session: Session, a: Json, _: Actor) -> Result:
    return session.list(a["record_type"], a["context"], a.get("cursor"), a["limit"], a.get("query"))


def _check(session: Session, a: Json, _: Actor) -> Result:
    return session.check(
        a.get("refs", ()), a.get("select", ()), a.get("ignore", ()), a.get("stats", False)
    )


def _context(session: Session, a: Json, _: Actor) -> Result:
    return session.context_for_change(a["ref"], a["limit"])


def _create(session: Session, a: Json, actor: Actor) -> Result:
    return session.create(a["record_type"], a["fields"], a["context"], actor, a.get("view"))


def _update(session: Session, a: Json, actor: Actor) -> Result:
    return session.update(a["ref"], a.get("set", {}), a.get("unset", ()), actor)


def _remove(session: Session, a: Json, actor: Actor) -> Result:
    return session.remove(a["ref"], actor)


def _use_template(session: Session, a: Json, actor: Actor) -> Result:
    return session.use_template(
        a["template"],
        a.get("parent"),
        a.get("assign", {}),
        a["copy"],
        a["context"],
        actor,
        a.get("lifecycle_status"),
    )


def _new_requirement(session: Session, a: Json, actor: Actor) -> Result:
    return session.new_requirement(a["title"], a["kind"], a.get("parent"), actor)


def _write_lines(
    result: Result, finding: text.FindingLine, pernocta_dir: Path, _: Path
) -> list[str]:
    written = cast(WriteResult, result)
    return [
        *text.write_lines(written, finding),
        *text.file_lines(written.files, pernocta_dir),
    ] or ["no change"]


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
        lines=lambda r, f, d, h: text.get_lines(cast(GetResult, r), f),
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
        lines=lambda r, f, d, h: text.list_lines(cast(ListResult, r)),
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
            "stats": Param(
                {
                    "type": "boolean",
                    "description": "Also the whole model's size: records by type, elements "
                    "bound and planned, unmapped files, and records per thousand lines of "
                    "bound code (the budget is 3 to 15).",
                },
                _flag,
            ),
        },
        result="CheckResult",
        run=_check,
        lines=lambda r, f, d, h: text.check_lines(cast(CheckResult, r), f),
    ),
    Tool(
        name="context_for_change",
        title="Context for a change",
        description=(
            "Everything a change to one element needs, in one call: its record; the "
            "requirements it satisfies, as links to their files and sections (read a file "
            "when you need its text); the invariants it takes part in, stated as sentences "
            "with whether they hold; the findings on it; its ports with their connections; "
            "its neighbours' ports, the interfaces the change must keep working with; where "
            "its code is, with line ranges; the templates it follows; and its children. Give "
            "a requirement to get this for each element that satisfies it, or a view for each "
            "element it draws. Call it before changing code. The result stays within "
            "`limit` characters of JSON, and lists what it left out and how to ask for it."
        ),
        params={
            "ref": Param(
                {**STRING, "description": "An element, a requirement or a view. " + REFERENCE},
                _text,
                required=True,
            ),
            "limit": Param(
                {
                    "type": "integer",
                    "minimum": 2_000,
                    "default": 30_000,
                    "description": "At most this many characters of JSON.",
                },
                _count(2_000),
            ),
        },
        result="ContextResult",
        run=_context,
        lines=lambda r, f, d, h: text.context_lines(cast(ContextResult, r), f, d, h),
        defaults={"limit": 30_000},
    ),
    Tool(
        name="create",
        title="Create a record",
        description=(
            "Add one record to the model, or to the project's templates: an element, port, "
            "connection, invariant, instance or view, or one of the project's own kinds or "
            "types. `fields` is the record as `get` returns it under `record`, without `id`, "
            "which pernocta assigns. References may be IDs or paths: an element's `parent`, a "
            "port's `element` and its `affected_by` inputs, a connection's `from` and `to`, an "
            "invariant's `from`, `to`, `within` and `unless_through`, which may also name "
            "`kind:<element kind>` for every element of that kind. For example "
            '`{"record_type": "element", "fields": {"name": "parser", "parent": "quakelog", '
            '"kinds": {"exact": ["c4.component"]}}}`, or a connection `{"record_type": '
            '"connection", "fields": {"from": "quakelog.cli:run", "to": "quakelog.sync:run", '
            '"kinds": {"exact": ["trigger"]}}}`. Give a record a `description`, a sentence or '
            "two on what it is for, where its name doesn't say. Give an element a "
            "`lifecycle_status`: "
            "`implementation` for code that exists, `proposed` for an element you suggest. "
            "The change is checked before anything is written: one that would leave the "
            "project unable to load is refused, with the problems. The result lists what was "
            "written and the findings the change added and resolved."
        ),
        params={
            "record_type": Param(
                {"enum": list(WRITABLE), "description": "What to create."},
                _choice(WRITABLE),
                required=True,
            ),
            "fields": Param(
                {"type": "object", "description": "The record's fields, without `id`."},
                _table,
                required=True,
            ),
            "context": CONTEXT_WRITE,
            "view": Param(
                {
                    **STRING,
                    "description": "For an element: the view to add it to. Default: its "
                    "parent's primary view, or the root view.",
                },
                _text,
            ),
            "model": MODEL,
        },
        result="WriteResult",
        run=_create,
        lines=_write_lines,
        read_only=False,
        defaults={"context": "model"},
    ),
    Tool(
        name="update",
        title="Update a record",
        description=(
            "Change fields of one record. Each field in `set` replaces that field whole: a "
            "list given is the new list, not an addition. Each name in `unset` removes a "
            "field, so it takes its default. An `id` never changes, nor the name of a kind or "
            "type. Moving an element is setting its `parent`. Checked before anything is "
            "written, as `create` is."
        ),
        params={
            "ref": Param({**STRING, "description": REFERENCE}, _text, required=True),
            "set": Param({"type": "object", "description": "Fields and their new values."}, _table),
            "unset": Param({**STRINGS, "description": "Fields to remove."}, _texts),
            "model": MODEL,
        },
        result="WriteResult",
        run=_update,
        lines=_write_lines,
        read_only=False,
    ),
    Tool(
        name="remove",
        title="Remove a record",
        description=(
            "Remove one record. An element takes its ports, their connections and the views "
            "of it; a port takes its connections. Refused, naming each reference, while "
            "anything else refers to it: an element's children, an invariant, a template "
            "entry. Remove or change those first."
        ),
        params={
            "ref": Param({**STRING, "description": REFERENCE}, _text, required=True),
            "model": MODEL,
        },
        result="WriteResult",
        run=_remove,
        lines=_write_lines,
        read_only=False,
        destructive=True,
    ),
    Tool(
        name="use_template",
        title="Use a template",
        description=(
            "Write an instance of a template, `custom:<name>` or `<pack>:<name>`: an instance "
            "record, and an image of each of the template's elements, ports, connections and "
            "invariants, each saying what it follows. `assign` makes existing records the "
            'images of parts of the template (`{"caller": "quakelog.cli", "callee": '
            '"quakelog.sync"}`, by a part\'s path within the template), so the instance is '
            "written around what exists; the parts not assigned are created, under `parent`. "
            "`copy` writes a starting point with no instance and no link to the template. "
            "`lifecycle_status` is set on every element created. The result's findings say "
            "whether the instance conforms."
        ),
        params={
            "template": Param(
                {**STRING, "description": "The template: `custom:<name>` or `<pack>:<name>`."},
                _text,
                required=True,
            ),
            "parent": Param(
                {**STRING, "description": "Where created top-level elements go. " + REFERENCE},
                _text,
            ),
            "assign": Param(
                {
                    "type": "object",
                    "additionalProperties": STRING,
                    "description": "Template part (a path within the template, `caller` or "
                    "`caller:call` for a port, or a template record ID) → an existing record.",
                },
                _pairs,
            ),
            "copy": Param({"type": "boolean", "default": False}, _flag),
            "lifecycle_status": Param(
                {
                    "enum": list(LIFECYCLE),
                    "description": "For the elements created: `implementation` for code that "
                    "exists, `proposed` for elements you suggest. Default: not stated.",
                },
                _choice(LIFECYCLE),
            ),
            "context": CONTEXT_WRITE,
            "model": MODEL,
        },
        result="WriteResult",
        run=_use_template,
        lines=_write_lines,
        read_only=False,
        defaults={"context": "model", "copy": False},
    ),
    Tool(
        name="new_requirement",
        title="Create a requirement",
        description=(
            "Create a requirement file, `pernocta/requirements/R-<ID>-<slug>.md`, with a "
            "title, a kind and an optional parent requirement. Write its body by editing the "
            "file afterwards: requirements are Markdown, and the file is yours to edit, "
            "except the block pernocta generates. Link elements to it with their `satisfies`."
        ),
        params={
            "title": Param({**STRING, "description": "One line."}, _text, required=True),
            "kind": Param(
                {"enum": list(REQUIREMENT_KINDS)}, _choice(REQUIREMENT_KINDS), required=True
            ),
            "parent": Param({**STRING, "description": "A parent requirement's ID."}, _text),
            "model": MODEL,
        },
        result="NewRequirementResult",
        run=_new_requirement,
        lines=lambda r, f, d, h: text.requirement_lines(cast(NewRequirementResult, r)),
        read_only=False,
    ),
)
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}
