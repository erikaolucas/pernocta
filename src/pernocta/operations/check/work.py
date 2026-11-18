"""Checking (api.md §4.2): the project's findings, kept to some codes or to the records some
references cover, with the project's numbers if asked (ADR 0031 §2) and its coupling (ADR
0034 §7), and its result."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pernocta.api import compare, reading
from pernocta.api.results import Json, Result, counted, counts, finding_json
from pernocta.check.stats import Stats
from pernocta.check.stats import stats as model_stats
from pernocta.problems import Finding

if TYPE_CHECKING:
    from pernocta.api.session import Session


@dataclass(frozen=True)
class CheckResult(Result):
    findings: tuple[Finding, ...]
    stats: Stats | None = None  # the whole project's, when asked for (ADR 0031 §2)
    coupling: Json | None = None  # with the stats (ADR 0034 §7): the declared graph's
    extracted: Json | None = None  # and the imports', when some were read

    def body(self) -> Json:
        found: Json = {
            "findings": [finding_json(f) for f in self.findings],
            "counts": counts(self.findings),
        }
        if self.stats is not None:
            found["stats"] = stats_json(self.stats)
        if self.coupling is not None:
            found["coupling"] = self.coupling
        if self.extracted is not None:
            found["extracted"] = self.extracted
        return found

    def summary(self) -> str:
        if not self.findings:
            return "no findings"
        return counted(counts(self.findings))

    @property
    def failed(self) -> bool:
        return any(str(f.severity) == "error" for f in self.findings)


def stats_json(stats: Stats) -> Json:
    return {
        "records": dict(stats.records),
        "total": stats.total,
        "elements": stats.elements,
        "bound": stats.bound,
        "planned": stats.planned,
        "external": stats.external,
        "unmapped": stats.unmapped,
        "bound_lines": stats.bound_lines,
        "per_thousand_lines": stats.per_thousand,
    }


def check(
    session: Session,
    refs: Iterable[str] = (),
    select: Iterable[str] = (),
    ignore: Iterable[str] = (),
    stats: bool = False,
) -> CheckResult:
    project = session.load()
    findings = project.findings
    sizes = model_stats(project.project, project.code, findings) if stats else None
    measured = compare.coupling_of(project) if stats else None
    coupling = None if measured is None else compare.coupling_json(measured, project)
    lifted = compare.extracted_of(project) if stats else None
    extracted = None if lifted is None else compare.coupling_json(lifted, project, extracted=True)
    wanted, unwanted = set(select), set(ignore)
    if wanted:
        findings = tuple(f for f in findings if f.code in wanted)
    if unwanted:
        findings = tuple(f for f in findings if f.code not in unwanted)
    scoped = list(refs)
    if scoped:
        records: set[str] = set()
        for ref in scoped:
            records |= reading.scope(project, reading.resolve(project, ref))
        findings = tuple(f for f in findings if f.location.record in records)
    return CheckResult(findings, sizes, coupling, extracted)
