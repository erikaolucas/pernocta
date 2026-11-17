"""`check` as text: every finding, then the counts; then the project's numbers, if asked."""

from __future__ import annotations

from pernocta.api.results import Json, counted, counts
from pernocta.check.stats import Stats
from pernocta.operations.check.work import CheckResult
from pernocta.text import FindingLine


def check_lines(result: CheckResult, finding: FindingLine) -> list[str]:
    """Every finding, then the counts, or that there are none; then the stats, if asked."""
    if not result.findings:
        lines = ["no findings"]
    else:
        lines = [*(finding(f) for f in result.findings), "", counted(counts(result.findings))]
    if result.stats is not None:
        lines += ["", *stats_lines(result.stats)]
    if result.coupling is not None:
        lines += coupling_lines(result.coupling)
    return lines


def stats_lines(stats: Stats) -> list[str]:
    records = ", ".join(_number(n, t) for t, n in stats.records.items())
    rate = stats.per_thousand
    per = "no code is bound" if rate is None else f"{rate} records per thousand lines"
    return [
        f"records: {stats.total}" + (f" ({records})" if records else ""),
        f"elements: {stats.elements}, {stats.bound} bound, {stats.planned} planned, "
        f"{stats.external} external",
        f"unmapped: {_number(stats.unmapped, 'file')}",
        f"bound code: {_number(stats.bound_lines, 'line')}; {per}",
    ]


def coupling_lines(coupling: Json) -> list[str]:
    """Propagation cost and cycles along `requires` (ADR 0034 §7)."""
    cost = coupling["propagation_cost"]
    if cost is None:
        return ["coupling: no elements"]
    elements = _number(coupling["elements"], "element")
    edges = _number(coupling["edges"], "requires edge")
    cycles = _number(len(coupling["cycles"]), "cycle")
    lines = [f"coupling: propagation cost {cost:.1%} over {elements} and {edges}; {cycles}"]
    lines += [f"  cycle: {', '.join(m['path'] or m['id'] for m in c)}" for c in coupling["cycles"]]
    return lines


def _number(n: int, noun: str) -> str:
    noun = "template record" if noun == "template" else noun
    return f"{n:,} {noun}{'s' * (n != 1)}"
