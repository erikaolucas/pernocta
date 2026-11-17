"""Checking (api.md §4.2): the project's findings, kept to some codes or to the records some
references cover, with the project's numbers if asked (ADR 0031 §2)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from pernocta.api import reading
from pernocta.api.results import CheckResult
from pernocta.check.stats import stats as model_stats

if TYPE_CHECKING:
    from pernocta.api.session import Session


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
    return CheckResult(findings, sizes)
