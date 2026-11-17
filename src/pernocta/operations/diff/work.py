"""Two states of the project compared (ADR 0029): a git revision, `HEAD` unless another is
given, against another revision or the working tree."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pernocta.api.compare import Comparison, compare
from pernocta.api.results import Json, Result
from pernocta.text import comparison_summary

if TYPE_CHECKING:
    from pernocta.api.session import Session


@dataclass(frozen=True)
class DiffResult(Result):
    base: Json  # `rev` and `commit`
    head: Json | None  # likewise; None: the working tree
    comparison: Comparison

    def body(self) -> Json:
        return {"base": self.base, "head": self.head, "comparison": self.comparison.json()}

    def summary(self) -> str:
        changed = comparison_summary(self.comparison)
        to = "the working tree" if self.head is None else self.head["rev"]
        span = f"from {self.base['rev']} to {to}"
        return f"{span}: {changed}" if changed else f"{span}: nothing changed"


def diff(session: Session, base: str = "HEAD", head: str | None = None) -> DiffResult:
    after = session.state(head)
    before = session.state(base)
    assert before.revision is not None
    return DiffResult(before.revision, after.revision, compare(before, after))
