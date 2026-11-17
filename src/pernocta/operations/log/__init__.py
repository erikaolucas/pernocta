"""`pernocta log [<ref>]` (ADR 0034 §2): the commits that changed a record, or its element's
code, newest first; without a reference, the commits that changed records. The command
line's only."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.log.work import LogResult


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.operations.log import work

    return work.log(invocation.session(), arguments.get("ref"), arguments["limit"])


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    from pernocta.operations.log import text

    return text.log_lines(cast("LogResult", result))


_RECORD = schemas.obj(
    "LogRecord",
    record_type=schemas.STRING,
    key=schemas.STRING,
    context=schemas.STRING,
    path=schemas.nullable(schemas.STRING),
    change={"enum": ["added", "changed", "removed"]},
    fields=schemas.STRINGS,
)
_ENTRY = schemas.obj(
    "LogEntry",
    commit=schemas.STRING,
    author=schemas.STRING,
    date=schemas.STRING,
    subject=schemas.STRING,
    records=schemas.array(schemas.ref("LogRecord")),
    code=schemas.STRINGS,
)

OPERATIONS = (
    operations.Operation(
        name="log",
        params=(
            operations.Param(
                "ref",
                {
                    **schemas.STRING,
                    "description": f"{operations.REFERENCE} Without one, every commit that "
                    "changed records.",
                },
                operations.text,
                positional=True,
            ),
            operations.Param(
                "limit",
                {
                    **schemas.INTEGER,
                    "minimum": 1,
                    "default": 20,
                    "description": "At most this many commits, newest first.",
                },
                operations.count(1),
            ),
        ),
        result="LogResult",
        schemas={
            "LogRecord": _RECORD,
            "LogEntry": _ENTRY,
            "LogResult": schemas.result(
                "LogResult",
                ref=schemas.nullable(schemas.ref("RefObject")),
                entries=schemas.array(schemas.ref("LogEntry")),
                more=schemas.BOOLEAN,
            ),
        },
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("log",),
            "Show the commits that changed a record or its element's code, newest first; "
            "without one, the commits that changed records.",
        ),
    ),
)
