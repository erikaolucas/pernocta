"""The working tree against `HEAD` (ADR 0034 §2): the comparison of the two states
(`pernocta.api.compare`), and the commit it was made against."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pernocta.api.compare import Comparison, compare
from pernocta.api.results import Json, Result
from pernocta.text import comparison_summary

if TYPE_CHECKING:
    from pernocta.api.session import Session

BASE = "HEAD"


@dataclass(frozen=True)
class StatusResult(Result):
    base: Json  # the revision compared against: `rev` and `commit`
    comparison: Comparison

    def body(self) -> Json:
        return {"base": self.base, "comparison": self.comparison.json()}

    def summary(self) -> str:
        since = f"since {self.base['rev']}"
        changed = comparison_summary(self.comparison)
        return f"changed {since}: {changed}" if changed else f"nothing changed {since}"


def status(session: Session) -> StatusResult:
    head = session.state()
    base = session.state(BASE)
    assert base.revision is not None
    return StatusResult(base.revision, compare(base, head))
