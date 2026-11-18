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
    if result.extracted is not None:
        lines += coupling_lines(result.extracted, "coupling of the imports")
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


def coupling_lines(coupling: Json, title: str = "coupling") -> list[str]:
    """Propagation cost, cycles and edges between siblings along `requires`, and for the
    imports the undeclared edges (ADR 0034 §7)."""
    cost = coupling["propagation_cost"]
    if cost is None:
        return [f"{title}: no elements"]
    elements = _number(coupling["elements"], "element")
    edges = _number(coupling["edges"], "requires edge")
    cycles = _number(len(coupling["cycles"]), "cycle")
    lines = [f"{title}: propagation cost {cost:.1%} over {elements} and {edges}; {cycles}"]
    lines += [f"  cycle: {', '.join(_path(m) for m in c)}" for c in coupling["cycles"]]
    siblings = coupling["siblings"]
    total = sum(s["edges"] for s in siblings)
    shown = ", ".join(
        f"{'the top level' if s['parent'] is None else _path(s['parent'])} {s['edges']}"
        for s in siblings
    )
    lines.append(f"  between siblings: {total}" + (f" ({shown})" if shown else ""))
    if "undeclared" in coupling:
        lines.append(f"  undeclared (D2): {coupling['undeclared']}")
    return lines


def _path(ref: Json) -> str:
    return ref["path"] or ref["id"]


def _number(n: int, noun: str) -> str:
    noun = "template record" if noun == "template" else noun
    return f"{n:,} {noun}{'s' * (n != 1)}"
