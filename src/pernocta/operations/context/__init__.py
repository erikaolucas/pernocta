"""`pernocta context` and the MCP tool `context_for_change` (api.md §4.16, ADR 0028 §2): what
a change to an element, a requirement's elements or a view's needs, in one bounded result."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta import text
from pernocta.api import operations, schemas
from pernocta.api.results import ContextResult

if TYPE_CHECKING:
    from pernocta.api.results import Result


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    return invocation.session().context_for_change(a["ref"], a["limit"])


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    return text.context_lines(cast(ContextResult, result), finding, pernocta_dir, here)


OPERATIONS = (
    operations.Operation(
        name="context",
        params=(
            operations.Param(
                "ref",
                {
                    **schemas.STRING,
                    "description": "An element, a requirement or a view. " + operations.REFERENCE,
                },
                operations.text,
                required=True,
                positional=True,
                metavar="REF",
            ),
            operations.Param(
                "limit",
                {
                    **schemas.INTEGER,
                    "minimum": 2_000,
                    "default": 30_000,
                    "description": "At most this many characters of JSON; what doesn't fit is "
                    "listed as omitted.",
                },
                operations.count(2_000),
            ),
        ),
        result="ContextResult",
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("context",),
            "What a change to REF needs: an element, a requirement's elements, or a view's, "
            "with their requirements, invariants, findings, ports, neighbours, code and "
            "templates.",
            headline=True,
        ),
        agent=operations.Agent(
            "context_for_change",
            "Context for a change",
            "Everything a change to one element needs, in one call: its record; the "
            "requirements it satisfies, as links to their files and sections (read a file "
            "when you need its text); the invariants it takes part in, stated as sentences "
            "with whether they hold; the findings on it; its ports with their connections; "
            "its neighbours' ports, the interfaces the change must keep working with; where "
            "its code is, with line ranges; the templates it follows; and its children. Give "
            "a requirement to get this for each element that satisfies it, or a view for each "
            "element it draws. Call it before changing code. The result stays within "
            "`limit` characters of JSON, and lists what it left out and how to ask for it.",
        ),
    ),
)
