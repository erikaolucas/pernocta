"""Requirement coverage (phase 2 plan's D6), at the project level.

| Code | Finding |
|---|---|
| D6 | A requirement that no element or invariant satisfies (info) |

Whether an element should satisfy something is not judged yet: "non-trivial" has no
definition in the model.
"""

from __future__ import annotations

from pernocta.store import LoadResult
from pernocta.store.problems import Finding, Location, Severity


def requirement_findings(project: LoadResult) -> list[Finding]:
    model = project.model
    covered = {
        reference.partition("#")[0]
        for records in (model.elements.values(), model.invariants.values())
        for record in records
        for reference in record.satisfies
    }
    return [
        Finding(
            "D6",
            Severity.INFO,
            "no element or invariant satisfies this requirement",
            Location(file=requirement.file, line=2, record=requirement.id),
        )
        for requirement in project.requirements.values()
        if requirement.id not in covered
    ]
