"""`pernocta init` (cli.md §5.1, api.md §4.1): a new, empty project. It needs none."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.results import InitResult

if TYPE_CHECKING:
    from pernocta.api.results import Result


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.api.session import init

    given = arguments.get("directory")
    target = Path(given) if given is not None else invocation.directory
    return init(target, arguments["name"], invocation.actor)


def _notes(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    return [f"created {path}" for path in cast(InitResult, result).written]


OPERATIONS = (
    operations.Operation(
        name="init",
        params=(
            operations.Param(
                "directory",
                {**schemas.STRING, "description": "Where (default: here, or -C)."},
                operations.text,
                positional=True,
                metavar="[DIRECTORY]",
            ),
            operations.Param(
                "name",
                {**schemas.STRING, "default": "project", "description": "The project's name."},
                operations.text,
            ),
        ),
        result="InitResult",
        schemas={"InitResult": schemas.result("InitResult", written=schemas.STRINGS)},
        run=_run,
        lines=lambda result, finding, pernocta_dir, here: [],
        notes=_notes,
        writes=True,
        terminal=operations.Terminal(
            ("init",), "Create a new, empty project in DIRECTORY (default: here, or -C)."
        ),
    ),
)
