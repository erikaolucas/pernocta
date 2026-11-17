"""Reading records (api.md §4.3, §4.4): `pernocta show` and the MCP tool `get`, one record and
its neighbourhood; the MCP tool `list`, records of a type a page at a time. The reading is
the core API's (`pernocta.api.reading`), since the MCP server's resources read the same way;
this slice offers it as commands and tools, with its text."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.names import NAME_TYPES
from pernocta.api.reading import SPECS
from pernocta.api.results import GetResult, ListResult

if TYPE_CHECKING:
    from pernocta.api.results import Result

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
                {**schemas.STRING, "description": operations.REFERENCE},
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
            "Show one record (an ID, path or template reference) and its neighbourhood.",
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
