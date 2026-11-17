"""`pernocta format` (cli.md §5.5, api.md §4.5): the model, template and requirement files
rewritten in the one canonical form pernocta writes (ADR 0010)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.format.work import FormatResult


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.operations.format import work

    return work.format(invocation.session(), arguments["check"], invocation.actor)


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    formatted = cast("FormatResult", result)
    verb = "not canonical" if formatted.checked_only else "rewrote"
    return [f"{verb}: {path}" for path in formatted.rewritten] or ["every file is canonical"]


def _exit(result: Result, arguments: operations.Json) -> int:
    return 1 if arguments["check"] and not cast("FormatResult", result).canonical else 0


OPERATIONS = (
    operations.Operation(
        name="format",
        params=(
            operations.Param(
                "check",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Write nothing; fail if not canonical.",
                },
                operations.flag,
            ),
        ),
        result="FormatResult",
        schemas={
            "FormatResult": schemas.result(
                "FormatResult", rewritten=schemas.STRINGS, canonical=schemas.BOOLEAN
            )
        },
        run=_run,
        lines=_lines,
        writes=True,
        terminal=operations.Terminal(
            ("format",), "Rewrite the model and template files in canonical form.", _exit
        ),
    ),
)
