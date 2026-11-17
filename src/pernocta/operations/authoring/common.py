"""What the authoring operations share: their parameters, how options become a record's
fields, and the text of a write."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import LIFECYCLE, operations, schemas
from pernocta.api.results import WriteResult

if TYPE_CHECKING:
    from pernocta.api.results import Result

Param = operations.Param

REF = Param(
    "ref",
    {**schemas.STRING, "description": operations.REFERENCE},
    operations.text,
    required=True,
    positional=True,
    metavar="REF",
)
FIELDS = Param(
    "fields",
    {
        **schemas.OBJECT,
        "description": "Fields as a JSON object in the record's shape (api.md §4.3).",
    },
    operations.table,
)
DESCRIPTION = Param(
    "description",
    {**schemas.STRING, "description": "What it is for, in a sentence or two."},
    operations.text,
    metavar="TEXT",
)
CONTEXT = Param(
    "context",
    {
        **schemas.STRING,
        "default": "model",
        "description": "Write into the model (`model`), or the project's templates (`custom`); "
        "a new top-level template element or instance goes in one template: `custom:<name>`.",
    },
    operations.text,
    metavar="CONTEXT",
)
UNSET = Param(
    "unset",
    {**schemas.STRINGS, "description": "Remove a field (repeatable)."},
    operations.texts,
    metavar="FIELD",
)
KINDS = Param(
    "kinds",
    {**schemas.STRINGS, "description": "One of its kinds, exactly (repeatable)."},
    operations.texts,
    option="kind",
)
TYPE = Param("type", {**schemas.STRING, "description": "Its type, exactly."}, operations.text)
SATISFIES = Param(
    "satisfies",
    {**schemas.STRINGS, "description": "A requirement (repeatable)."},
    operations.texts,
    metavar="REQ",
)
LIFECYCLE_STATUS = Param(
    "lifecycle_status", {"enum": list(LIFECYCLE)}, operations.choice(LIFECYCLE)
)


def fields(arguments: operations.Json, *names: str) -> dict[str, object]:
    """`fields`, with the named arguments given on top of it: `kinds` and `type` exactly."""
    found: dict[str, object] = dict(arguments.get("fields", {}))
    for name in names:
        value = arguments.get(name)
        if value is None or value == []:
            continue
        if name == "kinds":
            value = {"exact": list(cast(list[str], value))}
        elif name == "type":
            value = {"exact": value}
        found[name] = value
    return found


def merged(results: list[WriteResult]) -> WriteResult:
    """Several writes as one: everything each did, the last revision."""
    first, *rest = results
    for result in rest:
        first = replace(
            first,
            created=first.created + result.created,
            updated=first.updated + result.updated,
            removed=first.removed + result.removed,
            files=tuple(sorted({*first.files, *result.files})),
            findings_added=first.findings_added + result.findings_added,
            findings_resolved=first.findings_resolved + result.findings_resolved,
            revision=result.revision,
        )
    return first


def lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.authoring import text

    written = cast(WriteResult, result)
    return text.write_lines(written, finding) or ([] if written.files else ["no change"])


def notes(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    from pernocta.operations.authoring import text

    return text.file_lines(cast(WriteResult, result).files, pernocta_dir)


def write(
    name: str,
    params: tuple[Param, ...],
    run: Callable[[operations.Invocation, operations.Json], Result],
    terminal: operations.Terminal | None = None,
    agent: operations.Agent | None = None,
) -> operations.Operation:
    """An authoring operation: it writes, and its result is a `WriteResult`."""
    return operations.Operation(
        name=name,
        params=params,
        result="WriteResult",
        run=run,
        lines=lines,
        notes=notes,
        writes=True,
        terminal=terminal,
        agent=agent,
    )
