"""The working tree against `HEAD` (ADR 0034 §2): the comparison of the two states
(`pernocta.api.compare`), and the commit it was made against."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pernocta.api.compare import Comparison, compare
from pernocta.api.results import Json, Result
from pernocta.api.states import state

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
        c = self.comparison
        records = c.records
        parts = [
            f"{n} {what}"
            for n, what in (
                (len(records.added) + len(records.changed) + len(records.removed), "records"),
                (len(c.scope.elements), "elements' code"),
                (len(c.scope.unmapped), "unmapped files"),
                (len(c.findings_added) + len(c.findings_resolved), "findings"),
            )
            if n
        ]
        since = f"since {self.base['rev']}"
        return f"changed {since}: {', '.join(parts)}" if parts else f"nothing changed {since}"


def status(session: Session) -> StatusResult:
    head = session.state()
    with session.at(BASE) as snapshot:
        base = state(snapshot.project)
        revision = snapshot.revision()
    return StatusResult(revision, compare(base, head))
