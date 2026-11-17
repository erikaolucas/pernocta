"""The authoring commands (cli.md §5.7, §5.8): `element`, `port`, `link`, `unlink`,
`invariant`, `view` and `template use`, each with options for the fields it sets most."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from pernocta.api import operations, schemas
from pernocta.api.errors import UsageError
from pernocta.operations.authoring.common import (
    CONTEXT,
    DESCRIPTION,
    FIELDS,
    KINDS,
    LIFECYCLE_STATUS,
    REF,
    SATISFIES,
    TYPE,
    UNSET,
    Param,
    fields,
    merged,
    write,
)

if TYPE_CHECKING:
    from pernocta.api.results import Result

type _A = operations.Json
type _I = operations.Invocation
Terminal = operations.Terminal


def _ref(name: str, metavar: str, description: str | None = None) -> Param:
    schema = {**schemas.STRING, **({"description": description} if description else {})}
    return Param(name, schema, operations.text, required=True, positional=True, metavar=metavar)


def _refs(name: str, description: str, option: str | None = None) -> Param:
    return Param(
        name,
        {**schemas.STRINGS, "description": description},
        operations.texts,
        option=option,
        metavar="REF",
    )


def _text(name: str, description: str | None = None, metavar: str | None = None) -> Param:
    schema = {**schemas.STRING, **({"description": description} if description else {})}
    return Param(name, schema, operations.text, metavar=metavar)


def _flag(name: str, description: str) -> Param:
    return Param(
        name, {**schemas.BOOLEAN, "default": False, "description": description}, operations.flag
    )


NAME = _ref("name", "NAME")
DEPTH = Param("depth", {**schemas.INTEGER, "minimum": 0}, operations.count(0))


# ---- elements


def _element_add(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    names = ("name", "parent", "kinds", "lifecycle_status", "binds", "satisfies", "description")
    record = fields(a, *names)
    return work.create(i.session(), "element", record, a["context"], i.actor, view=a.get("view"))


def _element_edit(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "name", "kinds", "lifecycle_status", "satisfies", "description")
    return work.update(i.session(), a["ref"], record, a.get("unset", ()), i.actor)


def _element_move(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    if ("parent" in a) == a["top_level"]:
        raise UsageError("give --parent or --top-level")
    if a["top_level"]:
        return work.update(i.session(), a["ref"], unset=["parent"], actor=i.actor)
    return work.update(i.session(), a["ref"], {"parent": a["parent"]}, actor=i.actor)


def _element_bind(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    session = i.session()
    current = cast(list[str], session.get(a["ref"], depth=0).record.get("binds", []))
    given = set(cast(list[str], a["bindings"]))
    wanted = set(current) - given if a["remove"] else set(current) | given
    if not wanted:
        return work.update(session, a["ref"], unset=["binds"], actor=i.actor)
    return work.update(session, a["ref"], {"binds": sorted(wanted)}, actor=i.actor)


def _remove(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    return work.remove(i.session(), a["ref"], i.actor)


# ---- ports and connections


def _port_add(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "element", "name", "direction", "kinds", "type", "description")
    return work.create(i.session(), "port", record, a["context"], i.actor)


def _port_edit(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "name", "kinds", "type", "description")
    return work.update(i.session(), a["ref"], record, a.get("unset", ()), i.actor)


def _link(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "kinds", "type", "phase", "description")
    record["from"], record["to"] = a["from"], a["to"]
    return work.create(i.session(), "connection", record, a["context"], i.actor)


def _unlink(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    refs = cast(list[str], a["refs"])
    session = i.session()
    if len(refs) == 1:
        return work.remove(session, refs[0], i.actor)
    if len(refs) != 2:
        raise UsageError("give one connection, or two ports")
    from_id, to_id = session.resolve(refs[0]).id, session.resolve(refs[1]).id
    found: list[str] = []
    entries = cast(list[dict[str, Any]], session.get(from_id).neighbourhood.get("connections", []))
    for entry in entries:
        record = session.get(entry["ref"]["id"], depth=0).record
        if record.get("from") == from_id and record.get("to") == to_id:
            found.append(entry["ref"]["id"])
    if not found:
        raise UsageError(f"no connection from {refs[0]} to {refs[1]}")
    return merged([work.remove(session, c, i.actor) for c in found])


# ---- invariants, views and templates


def _invariant_add(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    names = ("kind", "shape", "from", "to", "within", "unless_through", "satisfies", "description")
    return work.create(i.session(), "invariant", fields(a, *names), a["context"], i.actor)


def _view_add(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "name", "of", "depth", "elements")
    if a["primary"]:
        record["primary"] = True
    return work.create(i.session(), "view", record, actor=i.actor)


def _view_edit(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    record = fields(a, "name", "depth", "elements", "expanded", "hidden")
    return work.update(i.session(), a["ref"], record, a.get("unset", ()), i.actor)


def _template_use(i: _I, a: _A) -> Result:
    from pernocta.operations.authoring import work

    pairs: dict[str, str] = {}
    for item in cast(list[str], a.get("assign", [])):
        part, separator, ref = item.partition("=")
        if not separator or not part or not ref:
            raise UsageError(f"--as: {item!r} isn't PART=REF")
        pairs[part] = ref
    session = i.session()
    return work.use_template(
        session, a["template"], a.get("parent"), pairs, a["copy"], a["context"], i.actor
    )


ELEMENTS = "Elements: add, edit, move, bind and remove."
PORTS = "Ports: add, edit and remove."
INVARIANTS = "Invariants: add and remove."
VIEWS = "Views: add, edit and remove. Exporters draw them (ADR 0027)."

OPERATIONS = (
    write(
        "element_add",
        (
            NAME,
            _text("parent", "Its parent; none: top level.", "REF"),
            KINDS,
            LIFECYCLE_STATUS,
            Param(
                "binds",
                {**schemas.STRINGS, "description": "A binding (repeatable)."},
                operations.texts,
                option="bind",
                metavar="BINDING",
            ),
            SATISFIES,
            _text("view", "The view to add it to.", "VIEW"),
            DESCRIPTION,
            CONTEXT,
            FIELDS,
        ),
        _element_add,
        Terminal(
            ("element", "add"),
            "Create an element called NAME, added to VIEW or to its parent's primary view.",
            group=ELEMENTS,
        ),
    ),
    write(
        "element_edit",
        (REF, _text("name"), KINDS, LIFECYCLE_STATUS, SATISFIES, DESCRIPTION, UNSET, FIELDS),
        _element_edit,
        Terminal(("element", "edit"), "Change the fields of the element REF.", group=ELEMENTS),
    ),
    write(
        "element_move",
        (
            REF,
            _text("parent", "Its new parent.", "REF"),
            _flag("top_level", "Give it no parent."),
        ),
        _element_move,
        Terminal(
            ("element", "move"),
            "Move the element REF into another parent, or to the top level.",
            group=ELEMENTS,
        ),
    ),
    write(
        "element_bind",
        (
            REF,
            Param(
                "bindings",
                schemas.STRINGS,
                operations.texts,
                required=True,
                positional=True,
                metavar="BINDINGS...",
            ),
            _flag("remove", "Remove these bindings instead."),
        ),
        _element_bind,
        Terminal(
            ("element", "bind"),
            "Add BINDINGS to the element REF (`path:<glob>`, `<language>:<symbol>`).",
            group=ELEMENTS,
        ),
    ),
    write(
        "element_remove",
        (REF,),
        _remove,
        Terminal(
            ("element", "remove"),
            "Remove the element REF, with its ports and their connections.",
            group=ELEMENTS,
        ),
    ),
    write(
        "port_add",
        (
            _ref("element", "ELEMENT"),
            NAME,
            Param(
                "direction",
                {"enum": ["produces", "consumes"]},
                operations.choice(("produces", "consumes")),
                required=True,
                flags=True,
            ),
            KINDS,
            TYPE,
            DESCRIPTION,
            CONTEXT,
            FIELDS,
        ),
        _port_add,
        Terminal(("port", "add"), "Create a port called NAME on ELEMENT.", group=PORTS),
    ),
    write(
        "port_edit",
        (REF, _text("name"), KINDS, TYPE, DESCRIPTION, UNSET, FIELDS),
        _port_edit,
        Terminal(("port", "edit"), "Change the fields of the port REF.", group=PORTS),
    ),
    write(
        "port_remove",
        (REF,),
        _remove,
        Terminal(("port", "remove"), "Remove the port REF, with its connections.", group=PORTS),
    ),
    write(
        "link",
        (
            _ref("from", "FROM"),
            _ref("to", "TO"),
            KINDS,
            TYPE,
            Param(
                "phase",
                {"enum": ["build", "load", "run"]},
                operations.choice(("build", "load", "run")),
            ),
            DESCRIPTION,
            CONTEXT,
            FIELDS,
        ),
        _link,
        Terminal(("link",), "Connect the port FROM to the port TO."),
    ),
    write(
        "unlink",
        (
            Param(
                "refs",
                schemas.STRINGS,
                operations.texts,
                required=True,
                positional=True,
                metavar="CONNECTION | FROM TO",
            ),
        ),
        _unlink,
        Terminal(
            ("unlink",),
            "Remove a connection, or every connection from the port FROM to the port TO.",
        ),
    ),
    write(
        "invariant_add",
        (
            _ref("kind", "KIND"),
            Param(
                "shape",
                {"enum": ["no_path", "no_cycle"]},
                operations.choice(("no_path", "no_cycle")),
                required=True,
            ),
            _refs(
                "from",
                "An element, a port, or kind:<element kind> for every element of it (repeatable).",
            ),
            _refs("to", "Repeatable."),
            _refs("within", "Repeatable."),
            _refs("unless_through", "Repeatable."),
            SATISFIES,
            DESCRIPTION,
            CONTEXT,
            FIELDS,
        ),
        _invariant_add,
        Terminal(
            ("invariant", "add"),
            "Create an invariant over paths of the connection kind KIND.",
            group=INVARIANTS,
        ),
    ),
    write(
        "invariant_remove",
        (REF,),
        _remove,
        Terminal(("invariant", "remove"), "Remove the invariant REF.", group=INVARIANTS),
    ),
    write(
        "view_add",
        (
            NAME,
            _text("of", "The element the view is of.", "REF"),
            Param(
                "depth",
                {**schemas.INTEGER, "minimum": 0, "description": "Levels below it drawn."},
                operations.count(0),
            ),
            _flag("primary", "The view entering the element opens."),
            _refs("elements", "Repeatable.", option="element"),
            FIELDS,
        ),
        _view_add,
        Terminal(("view", "add"), "Create a view called NAME.", group=VIEWS),
    ),
    write(
        "view_edit",
        (
            REF,
            _text("name"),
            DEPTH,
            _refs("elements", "Repeatable.", option="element"),
            _refs("expanded", "Repeatable."),
            _refs("hidden", "Repeatable."),
            UNSET,
            FIELDS,
        ),
        _view_edit,
        Terminal(
            ("view", "edit"),
            "Change the fields of the view REF; a repeated option replaces that field's list.",
            group=VIEWS,
        ),
    ),
    write(
        "view_remove",
        (REF,),
        _remove,
        Terminal(("view", "remove"), "Remove the view REF.", group=VIEWS),
    ),
    write(
        "template_use",
        (
            _ref("template", "TEMPLATE"),
            _text("parent", "The parent of the elements it creates at the top.", "REF"),
            Param(
                "assign",
                {
                    **schemas.STRINGS,
                    "description": "An existing record as the image of a part of the template "
                    "(repeatable).",
                },
                operations.texts,
                option="as",
                metavar="PART=REF",
            ),
            _flag("copy", "Write a starting point that keeps no link."),
            CONTEXT,
        ),
        _template_use,
        Terminal(
            ("template", "use"),
            "Write an instance of TEMPLATE (`<owner>:<name>`): an instance record, and an image "
            "of each of its records.",
            group="Templates: write instances of them.",
        ),
    ),
)
