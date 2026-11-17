"""`pernocta check` and the MCP tool `check` (cli.md §5.2, api.md §4.2): every finding, graded,
with the project's numbers if asked (ADR 0031 §2)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta import text
from pernocta.api import operations, schemas
from pernocta.api.results import CheckResult

if TYPE_CHECKING:
    from pernocta.api.results import Result


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    session = invocation.session()
    return session.check(
        a.get("refs", ()), set(a.get("select", ())), set(a.get("ignore", ())), a["stats"]
    )


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    return text.check_lines(cast(CheckResult, result), finding)


OPERATIONS = (
    operations.Operation(
        name="check",
        params=(
            operations.Param(
                "refs",
                {
                    **schemas.STRINGS,
                    "description": "Only findings on these records. " + operations.REFERENCE,
                },
                operations.texts,
                positional=True,
                metavar="[REFS]...",
            ),
            operations.Param(
                "select",
                {
                    **schemas.STRINGS,
                    "description": "Only these finding codes (`D1`, `G10`, …), comma-separated "
                    "or repeated.",
                },
                operations.codes,
                option="select-findings",
                metavar="CODES",
            ),
            operations.Param(
                "ignore",
                {**schemas.STRINGS, "description": "Leave out these finding codes."},
                operations.codes,
                option="ignore-findings",
                metavar="CODES",
            ),
            operations.Param(
                "stats",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Also the whole model's size: records by type, elements "
                    "bound and planned, unmapped files, and records per thousand lines of "
                    "bound code (the budget is 3 to 15).",
                },
                operations.flag,
            ),
        ),
        result="CheckResult",
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("check",),
            "Report every finding, limited to REFS if given. Fails on errors only.",
            lambda result, arguments: 1 if cast(CheckResult, result).failed else 0,
        ),
        agent=operations.Agent(
            "check",
            "Check the project",
            "Findings: where the code and the model disagree (a binding to code that doesn't "
            "exist, code no element covers), broken references, records that don't conform "
            "to their templates, violated invariants, and type mismatches across connections. "
            "Graded: an error is definite, a warning possible, info an open question. Scope "
            "it to records with `refs` (an element covers its descendants, ports and "
            "connections), or to finding codes with `select` and `ignore`. Run it after "
            "changing code or structure.",
        ),
    ),
)
