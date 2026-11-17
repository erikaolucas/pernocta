"""Reading records (api.md §4.3, §4.4, §5): `pernocta show` and the MCP tool `get`, one record
and its neighbourhood; the MCP tool `list`, records of a type a page at a time; and the MCP
resources that name records, kinds, types, domains, icons and requirements by URI, which
`get`'s neighbourhoods link to. The reading is the core API's (`pernocta.api.reading`),
which other slices also read; this slice offers it as commands, tools and resources, with
its text."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.names import NAME_TYPES
from pernocta.api.reading import SPECS
from pernocta.api.results import GetResult, ListResult
from pernocta.api.uris import uri

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.api.session import Session

RECORD_TYPES = (*SPECS, "requirement", *NAME_TYPES)


def _get(invocation: operations.Invocation, a: operations.Json) -> Result:
    return invocation.session().get(a["ref"], a["depth"])


def _get_lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.show import text

    return text.get_lines(cast(GetResult, result), finding)


def _list(invocation: operations.Invocation, a: operations.Json) -> Result:
    session = invocation.session()
    return session.list(a["record_type"], a["context"], a.get("cursor"), a["limit"], a.get("query"))


def _list_lines(
    result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.show import text

    return text.list_lines(cast(ListResult, result))


OPERATIONS = (
    operations.Operation(
        name="get",
        params=(
            operations.Param(
                "ref",
                {
                    **schemas.STRING,
                    "description": f"{operations.REFERENCE} Add `@<rev>`, a git revision "
                    "(`HEAD~1`, a branch, a SHA), for the record as it was there.",
                },
                operations.text,
                required=True,
                positional=True,
                metavar="REF",
            ),
            operations.Param(
                "depth",
                {
                    **schemas.INTEGER,
                    "minimum": 0,
                    "default": 1,
                    "description": "0: the record alone. 1: its neighbourhood. Each step more "
                    "nests an element's children one level deeper.",
                },
                operations.count(0),
            ),
        ),
        result="GetResult",
        run=_get,
        lines=_get_lines,
        terminal=operations.Terminal(
            ("show",),
            "Show one record (an ID, path or template reference) and its neighbourhood; "
            "`<ref>@<rev>` shows it as it was at a git revision.",
            headline=True,
        ),
        agent=operations.Agent(
            "get",
            "Get a record",
            "One record of the project's structure or requirements, with its neighbourhood "
            "and the findings on it: for an element, its parent, children, ports and their "
            "connections, the requirements it satisfies, where its code is (files and line "
            "ranges), the templates it follows and the invariants that name it. Use it to "
            "understand a part of the system before changing its code.",
        ),
    ),
    operations.Operation(
        name="list",
        params=(
            operations.Param(
                "record_type",
                {"enum": list(RECORD_TYPES), "description": "What to list."},
                operations.choice(RECORD_TYPES),
                required=True,
            ),
            operations.Param(
                "query",
                {
                    **schemas.STRING,
                    "description": "Keep records containing this text, ignoring case.",
                },
                operations.text,
            ),
            operations.Param(
                "context",
                {
                    **schemas.STRING,
                    "default": "model",
                    "description": "`model`, or a template context: `custom` for the "
                    "project's templates, or a pack's ID.",
                },
                operations.text,
            ),
            operations.Param(
                "cursor",
                {**schemas.STRING, "description": "Where to start: a previous result's `next`."},
                operations.text,
            ),
            operations.Param(
                "limit",
                {**schemas.INTEGER, "minimum": 1, "maximum": 500, "default": 100},
                operations.count(1, 500),
            ),
        ),
        result="ListResult",
        run=_list,
        lines=_list_lines,
        agent=operations.Agent(
            "list",
            "List records",
            "Records of one type, sorted by ID, a page at a time, optionally only those whose "
            "ID, name, path, title or description contains `query`. Use it to find an "
            "element, a requirement or a kind by name.",
        ),
    ),
)


# ---- resources (api.md §5)

JSON = "application/json"


def _record(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.record(session, values["id"])


def _template_record(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.record(session, f"{values['owner']}:{values['id']}")


def _named(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.record(session, f"{uri.split('/')[2]}:{values['name']}")


def _icon(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.icon(session, uri, values["kind"])


def _requirement(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.requirement(session, values["id"])


def _requirement_html(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.show import resources

    return resources.requirement_html(session, values["id"])


def _requirements(session: Session) -> list[operations.Listed]:
    from pernocta.operations.show import resources

    return resources.requirements(session)


def _views(session: Session) -> list[operations.Listed]:
    from pernocta.operations.show import resources

    return resources.views(session)


RESOURCES = (
    *(
        operations.Resource(uri(name, "{id}"), name, description, JSON, _record)
        for name, description in (
            ("element", "An element and its neighbourhood"),
            ("port", "A port and its connections"),
            ("connection", "A connection"),
            ("invariant", "An invariant"),
            ("instance", "A template instance and its images"),
        )
    ),
    operations.Resource(
        uri("view", "{id}"), "view", "A view: what it draws", JSON, _record, listed=_views
    ),
    operations.Resource(
        uri("template", "{owner}", "{id}"),
        "template_record",
        "A record of a template context: `custom` or a pack's ID",
        JSON,
        _template_record,
    ),
    *(
        operations.Resource(uri(name, "{name}"), name, description, JSON, _named)
        for name, description in (
            ("kind", "A kind, from the project, a pack or the core"),
            ("type", "A named type"),
            ("domain", "A domain a pack declares"),
        )
    ),
    operations.Resource(uri("icon", "{kind}"), "icon", "A kind's icon", "image/svg+xml", _icon),
    operations.Resource(
        uri("requirement", "{id}"),
        "requirement",
        "A requirement file",
        "text/markdown",
        _requirement,
        listed=_requirements,
        forms={"text/html": _requirement_html},
    ),
)
