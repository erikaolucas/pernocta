"""`pernocta diff` and the MCP tool `diff` (ADR 0029, ADR 0034 §2): two states of the project
compared, at the level of structure and intent: records, lifecycle, the elements whose code
changed, unmapped files, bindings, requirements, invariants, coupling and findings. A state
is a git revision or the working tree. Proposals and `apply` come later (ADR 0029 §4)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.diff.work import DiffResult


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.operations.diff import work

    return work.diff(invocation.session(), arguments["base"], arguments.get("head"))


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.diff import text

    return text.diff_lines(cast("DiffResult", result), finding)


OPERATIONS = (
    operations.Operation(
        name="diff",
        params=(
            operations.Param(
                "base",
                {
                    **schemas.STRING,
                    "default": "HEAD",
                    "description": "The git revision to compare from: a ref, a SHA, `HEAD~1`.",
                },
                operations.text,
                positional=True,
            ),
            operations.Param(
                "head",
                {
                    **schemas.STRING,
                    "description": "The git revision to compare to; without one, the working tree.",
                },
                operations.text,
                positional=True,
            ),
        ),
        result="DiffResult",
        schemas={
            "DiffResult": schemas.result(
                "DiffResult",
                base=schemas.ref("Revision"),
                head=schemas.nullable(schemas.ref("Revision")),
                comparison=schemas.ref("Comparison"),
            )
        },
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("diff",),
            "Show what changed between two states, by structure and intent: a revision (HEAD "
            "by default) and another, or the working tree.",
        ),
        agent=operations.Agent(
            "diff",
            "Compare two states of the structure",
            "What changed between a git revision (`HEAD` by default) and another revision, or "
            "the working tree: records added, changed and removed, with their fields; "
            "lifecycle changes; the elements whose bound code changed, and changed files no "
            "element binds; bindings, requirement coverage and invariants that changed; "
            "coupling along `requires`; and findings added and resolved. After editing, call "
            "it without arguments: the elements it lists are the ones the change touched, and "
            "any outside the change's scope need a reason.",
        ),
    ),
)
