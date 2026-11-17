"""`status` as text: short, one line for each change, in sections that are left out when
nothing in them changed."""

from __future__ import annotations

from collections.abc import Iterable

from pernocta.api.compare import Comparison, CouplingChange
from pernocta.api.results import Json, Ref
from pernocta.operations.status.work import StatusResult
from pernocta.text import FindingLine


def status_lines(result: StatusResult, finding: FindingLine) -> list[str]:
    base = result.base
    c = result.comparison
    lines = [f"against {base['rev']} ({base['commit'][:12]})"]
    sections = [
        ("records", _records(c)),
        (
            "lifecycle",
            [f"{_name(x.ref)}: {_status(x.before)} → {_status(x.after)}" for x in c.lifecycle],
        ),
        ("code changed", [f"{_name(s.ref)}: {', '.join(s.files)}" for s in c.scope.elements]),
        ("unmapped", list(c.scope.unmapped)),
        ("bindings", _bindings(c)),
        ("requirements", _requirements(c)),
        ("invariants", _invariants(c)),
        ("coupling", _coupling(c.coupling)),
        (
            "findings",
            [f"+ {finding(f)}" for f in c.findings_added]
            + [f"- {finding(f)}" for f in c.findings_resolved],
        ),
    ]
    shown = [(title, entries) for title, entries in sections if entries]
    if not shown:
        return [*lines, "nothing changed"]
    for title, entries in shown:
        lines += ["", f"{title}:", *(f"  {e}" for e in entries)]
    return lines


def _records(c: Comparison) -> list[str]:
    records = c.records
    lines = [f"added    {r.summary()}" for r in records.added]
    for change in records.changed:
        what = [f.field for f in change.fields] + (["text"] if change.body else [])
        lines.append(f"changed  {change.ref.summary()}: {', '.join(what)}")
    lines += [f"removed  {r.summary()}" for r in records.removed]
    return lines


def _bindings(c: Comparison) -> list[str]:
    lines: list[str] = []
    for b in c.bindings:
        what: list[str] = []
        if b.before != b.after:
            what.append(f"resolves {b.before or 'unknown'} → {b.after or 'unknown'}")
        if b.added:
            what.append(f"names {_count(len(b.added), 'more piece')} of code")
        if b.removed:
            what.append(f"names {_count(len(b.removed), 'fewer piece')} of code")
        lines.append(f"{_name(b.ref)} {b.binding}: {'; '.join(what)}")
    return lines


def _requirements(c: Comparison) -> list[str]:
    lines: list[str] = []
    for r in c.requirements:
        what = [f"satisfied by {_name(s.ref)}" for s in r.satisfied_by_added]
        what += [f"no longer by {_name(s.ref)}" for s in r.satisfied_by_removed]
        what += [f"section {s} added" for s in r.sections_added]
        what += [f"section {s} removed" for s in r.sections_removed]
        lines.append(f"{r.ref.id}: {'; '.join(what)}")
    return lines


def _invariants(c: Comparison) -> list[str]:
    lines: list[str] = []
    for i in c.invariants:
        what: list[str] = []
        if i.before != i.after:
            what.append(f"{i.before or 'absent'} → {i.after or 'absent'}")
        if i.edges_added or i.edges_removed:
            what.append(
                f"its {i.kind} graph gained {len(i.edges_added)} and lost "
                f"{len(i.edges_removed)} connections"
            )
        lines.append(f"{i.ref.id}: {'; '.join(what)}")
    return lines


def _coupling(change: CouplingChange) -> list[str]:
    before, after = change.before, change.after
    moved = change.edges_added or change.edges_removed or change.cycles_formed
    if not (moved or change.cycles_broken) and _cost(before) == _cost(after):
        return []
    lines = [f"propagation cost {_percent(before)} → {_percent(after)}"]
    lines += [
        f"+ {_name(e.source)} requires {_name(e.target)}: {_count(e.pairs, 'pair')} more"
        for e in change.edges_added
    ]
    lines += [
        f"- {_name(e.source)} requires {_name(e.target)}: {_count(e.pairs, 'pair')} fewer"
        for e in change.edges_removed
    ]
    lines += [f"cycle formed: {_members(c)}" for c in change.cycles_formed]
    lines += [f"cycle broken: {_members(c)}" for c in change.cycles_broken]
    return lines


def _cost(coupling: Json | None) -> float | None:
    return None if coupling is None else coupling["propagation_cost"]


def _percent(coupling: Json | None) -> str:
    cost = _cost(coupling)
    return "none" if cost is None else f"{cost:.1%}"


def _members(cycle: Iterable[Ref]) -> str:
    """A cycle's elements by path, as a person reads them; the JSON has them by ID."""
    return ", ".join(sorted(_name(r) for r in cycle))


def _name(ref: Ref) -> str:
    return ref.path or ref.id


def _status(value: str | None) -> str:
    return value or "unstated"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'s' * (n != 1)}"
