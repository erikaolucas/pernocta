"""Writing a requirement's Markdown file (record-format §7, api.md §4.8): `pernocta req new`
and the MCP tool `new_requirement`."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import REQUIREMENT_KINDS, operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.new_requirement.work import NewRequirementResult


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    from pernocta.operations.new_requirement import work

    session = invocation.session()
    return work.new_requirement(session, a["title"], a["kind"], a.get("parent"), invocation.actor)


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    return [os.path.relpath(pernocta_dir / cast("NewRequirementResult", result).file, here)]


def _notes(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    return [f"created requirement {cast('NewRequirementResult', result).id}"]


OPERATIONS = (
    operations.Operation(
        name="new_requirement",
        params=(
            operations.Param(
                "title",
                {**schemas.STRING, "description": "One line."},
                operations.text,
                required=True,
                positional=True,
                metavar="TITLE",
            ),
            operations.Param(
                "kind",
                {
                    "enum": list(REQUIREMENT_KINDS),
                    "description": "What kind of requirement it is (record-format §7.1).",
                },
                operations.choice(REQUIREMENT_KINDS),
                required=True,
            ),
            operations.Param(
                "parent",
                {**schemas.STRING, "description": "The requirement it refines: its ID."},
                operations.text,
                metavar="REF",
            ),
        ),
        result="NewRequirementResult",
        schemas={
            "NewRequirementResult": schemas.result(
                "NewRequirementResult", id=schemas.STRING, file=schemas.STRING
            )
        },
        run=_run,
        lines=_lines,
        notes=_notes,
        writes=True,
        terminal=operations.Terminal(
            ("req", "new"),
            "Create a requirement titled TITLE, with an empty body to write.",
            group="Requirements: Markdown files in pernocta/requirements/.",
        ),
        agent=operations.Agent(
            "new_requirement",
            "Create a requirement",
            "Create a requirement file, `pernocta/requirements/R-<ID>-<slug>.md`, with a "
            "title, a kind and an optional parent requirement. Write its body by editing the "
            "file afterwards: requirements are Markdown, and the file is yours to edit, "
            "except the block pernocta generates. Link elements to it with their `satisfies`.",
            read_only=False,
        ),
    ),
)
