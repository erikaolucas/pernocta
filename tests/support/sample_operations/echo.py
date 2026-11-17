"""An operation slice for tests of registration and the interfaces (ADR 0034 §3): `echo`
repeats its words."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import cast

from pernocta.api import operations, schemas
from pernocta.api.results import Json, Result


@dataclass(frozen=True)
class EchoResult(Result):
    said: str
    by: str

    def body(self) -> Json:
        return {"said": self.said, "by": self.by}

    def summary(self) -> str:
        return self.said


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    said = " ".join(cast(list[str], a.get("words", [])) * a["times"])
    return EchoResult(said.upper() if a["loud"] else said, invocation.actor.kind)


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    return [cast(EchoResult, result).said or "(nothing)"]


OPERATIONS = (
    operations.Operation(
        name="echo",
        params=(
            operations.Param(
                "words", schemas.STRINGS, operations.texts, positional=True, metavar="WORDS"
            ),
            operations.Param(
                "times",
                {**schemas.INTEGER, "minimum": 1, "default": 1, "description": "How often."},
                operations.count(1),
            ),
            operations.Param("loud", {**schemas.BOOLEAN, "default": False}, operations.flag),
        ),
        result="EchoResult",
        schemas={
            "EchoResult": schemas.result("EchoResult", said=schemas.STRING, by=schemas.STRING)
        },
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("sample", "echo"),
            "Say WORDS again. Fails when there are none.",
            lambda result, arguments: 0 if cast(EchoResult, result).said else 1,
        ),
        agent=operations.Agent("echo", "Echo", "Say the words again."),
    ),
)
