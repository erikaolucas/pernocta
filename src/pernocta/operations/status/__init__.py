"""`pernocta status` (ADR 0034 §2, cli.md): the working tree against `HEAD`, short, as `git
status` reports files: the records added, changed and removed, the elements whose code
changed, unmapped files, bindings, requirements, invariants, coupling and findings. The
command line's only: an agent compares states with `diff`."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.status.work import StatusResult


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.operations.status import work

    return work.status(invocation.session())


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.status import text

    return text.status_lines(cast("StatusResult", result), finding)


OPERATIONS = (
    operations.Operation(
        name="status",
        params=(),
        result="StatusResult",
        schemas={
            "StatusResult": schemas.result(
                "StatusResult", base=schemas.ref("Revision"), comparison=schemas.ref("Comparison")
            )
        },
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("status",),
            "Show what changed since HEAD: records, the elements whose code changed, unmapped "
            "files, findings and coupling.",
        ),
    ),
)
