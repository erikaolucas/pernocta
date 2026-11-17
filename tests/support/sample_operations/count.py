"""An operation slice for tests of the interfaces: `count` counts a project's records of one
type, so it loads the project, and fails as an operation on the project does; its prompt,
`tally`, carries the count."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.results import Json, Result

if TYPE_CHECKING:
    from pernocta.api.session import Session


@dataclass(frozen=True)
class CountResult(Result):
    record_type: str
    count: int

    def body(self) -> Json:
        return {"record_type": self.record_type, "count": self.count}

    def summary(self) -> str:
        return f"{self.count} {self.record_type}s"


def _count(session: Session, record_type: str) -> CountResult:
    return CountResult(record_type, len(session.list(record_type, limit=1000).items))


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    return _count(invocation.session(), a["record_type"])


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    return [cast(CountResult, result).summary()]


def _tally(session: Session, a: Mapping[str, str], _: operations.FindingLine, here: Path) -> str:
    return f"Say that there are {_count(session, a['record_type']).summary()}."


OPERATIONS = (
    operations.Operation(
        name="count",
        params=(
            operations.Param(
                "record_type", schemas.STRING, operations.text, positional=True, required=True
            ),
        ),
        result="CountResult",
        schemas={
            "CountResult": schemas.result(
                "CountResult", record_type=schemas.STRING, count=schemas.INTEGER
            )
        },
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(("sample", "count"), "Count the records of one type."),
        agent=operations.Agent("count", "Count", "Count the records of one type."),
    ),
)

PROMPTS = (
    operations.Prompt(
        name="tally",
        title="Tally",
        description="Say how many records of one type there are.",
        arguments=(operations.Argument("record_type", "A record type.", required=True),),
        render=_tally,
    ),
)
