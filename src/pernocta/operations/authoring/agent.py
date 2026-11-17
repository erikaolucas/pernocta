"""The MCP write tools (api.md §4.9, §4.10, §8): `create`, `update`, `remove` and
`use_template`, one record or one instance at a time, in the record's own shape."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pernocta.api import LIFECYCLE, operations, schemas
from pernocta.operations.authoring.common import Param, write

if TYPE_CHECKING:
    from pernocta.api.results import Result

type _A = operations.Json
type _I = operations.Invocation
Agent = operations.Agent

WRITABLE = ("element", "port", "connection", "invariant", "instance", "view", "kind", "type")
REF = Param(
    "ref", {**schemas.STRING, "description": operations.REFERENCE}, operations.text, required=True
)
CONTEXT_WRITE = Param(
    "context",
    {
        **schemas.STRING,
        "default": "model",
        "description": "`model`, or `custom` for the project's templates. A new top-level "
        "element or instance of the templates goes in one template: `custom:<template>`.",
    },
    operations.text,
)


def _create(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    return work.create(
        i.session(), a["record_type"], a["fields"], a["context"], i.actor, a.get("view")
    )


def _update(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    return work.update(i.session(), a["ref"], a.get("set", {}), a.get("unset", ()), i.actor)


def _remove(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    return work.remove(i.session(), a["ref"], i.actor)


def _use_template(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    return work.use_template(
        i.session(),
        a["template"],
        a.get("parent"),
        a.get("assign", {}),
        a["copy"],
        a["context"],
        i.actor,
        a.get("lifecycle_status"),
    )


OPERATIONS = (
    write(
        "create",
        (
            Param(
                "record_type",
                {"enum": list(WRITABLE), "description": "What to create."},
                operations.choice(WRITABLE),
                required=True,
            ),
            Param(
                "fields",
                {**schemas.OBJECT, "description": "The record's fields, without `id`."},
                operations.table,
                required=True,
            ),
            CONTEXT_WRITE,
            Param(
                "view",
                {
                    **schemas.STRING,
                    "description": "For an element: the view to add it to. Default: its "
                    "parent's primary view, or the root view.",
                },
                operations.text,
            ),
        ),
        _create,
        agent=Agent(
            "create",
            "Create a record",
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
            "written and the findings the change added and resolved.",
            read_only=False,
        ),
    ),
    write(
        "update",
        (
            REF,
            Param(
                "set",
                {**schemas.OBJECT, "description": "Fields and their new values."},
                operations.table,
            ),
            Param(
                "unset", {**schemas.STRINGS, "description": "Fields to remove."}, operations.texts
            ),
        ),
        _update,
        agent=Agent(
            "update",
            "Update a record",
            "Change fields of one record. Each field in `set` replaces that field whole: a "
            "list given is the new list, not an addition. Each name in `unset` removes a "
            "field, so it takes its default. An `id` never changes, nor the name of a kind or "
            "type. Moving an element is setting its `parent`. Checked before anything is "
            "written, as `create` is.",
            read_only=False,
        ),
    ),
    write(
        "remove",
        (REF,),
        _remove,
        agent=Agent(
            "remove",
            "Remove a record",
            "Remove one record. An element takes its ports, their connections and the views "
            "of it; a port takes its connections. Refused, naming each reference, while "
            "anything else refers to it: an element's children, an invariant, a template "
            "entry. Remove or change those first.",
            read_only=False,
            destructive=True,
        ),
    ),
    write(
        "use_template",
        (
            Param(
                "template",
                {
                    **schemas.STRING,
                    "description": "The template: `custom:<name>` or `<pack>:<name>`.",
                },
                operations.text,
                required=True,
            ),
            Param(
                "parent",
                {
                    **schemas.STRING,
                    "description": "Where created top-level elements go. " + operations.REFERENCE,
                },
                operations.text,
            ),
            Param(
                "assign",
                {
                    "type": "object",
                    "additionalProperties": schemas.STRING,
                    "description": "Template part (a path within the template, `caller` or "
                    "`caller:call` for a port, or a template record ID) → an existing record.",
                },
                operations.pairs,
            ),
            Param("copy", {**schemas.BOOLEAN, "default": False}, operations.flag),
            Param(
                "lifecycle_status",
                {
                    "enum": list(LIFECYCLE),
                    "description": "For the elements created: `implementation` for code that "
                    "exists, `proposed` for elements you suggest. Default: not stated.",
                },
                operations.choice(LIFECYCLE),
            ),
            CONTEXT_WRITE,
        ),
        _use_template,
        agent=Agent(
            "use_template",
            "Use a template",
            "Write an instance of a template, `custom:<name>` or `<pack>:<name>`: an instance "
            "record, and an image of each of the template's elements, ports, connections and "
            "invariants, each saying what it follows. `assign` makes existing records the "
            'images of parts of the template (`{"caller": "quakelog.cli", "callee": '
            '"quakelog.sync"}`, by a part\'s path within the template), so the instance is '
            "written around what exists; the parts not assigned are created, under `parent`. "
            "`copy` writes a starting point with no instance and no link to the template. "
            "`lifecycle_status` is set on every element created. The result's findings say "
            "whether the instance conforms.",
            read_only=False,
        ),
    ),
)
