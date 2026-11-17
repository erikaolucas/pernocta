"""An operation slice for tests of the interfaces: `count` counts a project's records of one
type, so it loads the project, and fails as an operation on the project does; its prompt,
`tally`, carries the count; its resources are a count by URI, and each requirement's
title, which the server lists; `retitle` writes a requirement's title, as an operation
that writes."""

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


def _retitle(invocation: operations.Invocation, a: operations.Json) -> Result:
    session = invocation.session()
    (path,) = (session.dir / "requirements").glob(f"{a['id']}-*.md")
    text = path.read_text("utf-8")
    old = _requirements(session)[a["id"]]
    path.write_text(text.replace(f"title: {old}", f"title: {a['title']}", 1), "utf-8")
    return _count(session, "requirement")


SCHEMAS = {
    "CountResult": schemas.result("CountResult", record_type=schemas.STRING, count=schemas.INTEGER)
}

OPERATIONS = (
    operations.Operation(
        name="count",
        params=(
            operations.Param(
                "record_type", schemas.STRING, operations.text, positional=True, required=True
            ),
        ),
        result="CountResult",
        schemas=SCHEMAS,
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(("sample", "count"), "Count the records of one type."),
        agent=operations.Agent("count", "Count", "Count the records of one type."),
    ),
    operations.Operation(
        name="retitle",
        params=(
            operations.Param("id", schemas.STRING, operations.text, required=True),
            operations.Param("title", schemas.STRING, operations.text, required=True),
        ),
        result="CountResult",
        schemas=SCHEMAS,
        run=_retitle,
        lines=_lines,
        writes=True,
        agent=operations.Agent("retitle", "Retitle", "Retitle a requirement.", read_only=False),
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


def _count_resource(session: Session, uri: str, values: Mapping[str, str]) -> str:
    return str(_count(session, values["record_type"]).count)


def _requirements(session: Session) -> dict[str, str]:
    return {i["id"]: i["title"] for i in session.list("requirement", limit=1000).items}


def _title(session: Session, uri: str, values: Mapping[str, str]) -> str:
    return _requirements(session)[values["id"]]


def _titles(session: Session) -> list[operations.Listed]:
    return [
        operations.Listed(f"pernocta://title/{key}", key, title)
        for key, title in _requirements(session).items()
    ]


def _shouted(session: Session, uri: str, values: Mapping[str, str]) -> str:
    return _title(session, uri, values).upper()


RESOURCES = (
    operations.Resource(
        "pernocta://count/{record_type}",
        "count",
        "How many records of one type there are.",
        "text/plain",
        _count_resource,
    ),
    operations.Resource(
        "pernocta://title/{id}",
        "title",
        "A requirement's title.",
        "text/plain",
        _title,
        listed=_titles,
        forms={"text/x-shouted": _shouted},
    ),
)
