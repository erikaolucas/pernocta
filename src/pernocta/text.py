"""Text both interfaces and several slices share: findings and references as they read, and
two states compared (`status`, `diff`). Each operation's own text is its slice's (ADR 0034
§3): what the CLI prints (cli.md §5), and what MCP tools return beside their JSON (api.md
§8). Plain text; the CLI adds colour where a terminal wants it."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, cast

from pernocta.api import Finding, Location
from pernocta.api.compare import Comparison, CouplingChange
from pernocta.api.results import Json, Ref

type FindingLine = Callable[[Finding], str]


def where(location: Location, pernocta_dir: Path, here: Path) -> str:
    """`file:line`, the file relative to `here` if it is the project's."""
    if location.file is None:
        return "pernocta"
    path = location.file
    candidate = pernocta_dir / path
    shown = os.path.relpath(candidate, here) if candidate.exists() else path.as_posix()
    return f"{shown}:{location.line}" if location.line is not None else shown


def finding_line(finding: Finding, place: str, severity: str | None = None) -> str:
    """One finding: where, severity, code, the record and field, and the message."""
    record = finding.location.record
    field = finding.location.field
    target = "" if record is None else f" [{record}{'.' + field if field else ''}]"
    return f"{place}: {severity or finding.severity} {finding.code}{target} {finding.message}"


def plain_findings(pernocta_dir: Path, here: Path) -> FindingLine:
    """Findings without colour, with files relative to `here`."""
    return lambda f: finding_line(f, where(f.location, pernocta_dir, here))


def shown(ref: dict[str, Any]) -> str:
    """A reference by path and ID, its context first unless it is the model."""
    path = ref.get("path")
    context = "" if ref.get("context") == "model" else f"{ref.get('context')}:"
    return f"{path} ({context}{ref['id']})" if path else f"{context}{ref['id']}"


def entry(value: Any) -> str:
    """One neighbourhood entry on a line: references by path and ID, then the rest."""
    if not isinstance(value, dict):
        return str(value)
    fields = cast(dict[str, Any], value)
    if "record_type" in fields:  # a reference object
        return shown(fields)
    parts: list[str] = []
    for key, item in fields.items():
        if isinstance(item, dict) and "record_type" in item:
            reference = shown(cast(dict[str, Any], item))
            parts.append(reference if key == "ref" else f"{key} {reference}")
        elif isinstance(item, list) and item:
            inner = "; ".join(entry(v) for v in cast(list[Any], item))
            parts.append(f"{key}: {inner}")
        elif item not in (None, [], {}):
            parts.append(f"{key}: {item}")
    return ", ".join(parts)


# ---- two states compared (api.md §4.13.1)


def comparison_lines(c: Comparison, finding: FindingLine) -> list[str]:
    """One line for each change, in sections left out when nothing in them changed; no
    lines when nothing changed."""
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
        ("coupling of the imports", _coupling(c.extracted)),
        (
            "findings",
            [f"+ {finding(f)}" for f in c.findings_added]
            + [f"- {finding(f)}" for f in c.findings_resolved],
        ),
    ]
    lines: list[str] = []
    for title, entries in sections:
        if entries:
            lines += ["", f"{title}:", *(f"  {e}" for e in entries)]
    return lines


def comparison_summary(c: Comparison) -> str | None:
    """How much changed, in a few words; None if nothing did."""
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
    return ", ".join(parts) or None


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
    counts = [
        (f"{noun} {_measure(before, key)} → {_measure(after, key)}")
        for key, noun in (("siblings", "edges between siblings"), ("undeclared", "undeclared"))
        if _measure(before, key) != _measure(after, key)
    ]
    if not (moved or change.cycles_broken or counts) and _cost(before) == _cost(after):
        return []
    lines = [f"propagation cost {_percent(before)} → {_percent(after)}", *counts]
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


def _measure(coupling: Json | None, key: str) -> str:
    """A count in one side's coupling: sibling edges summed; `none` where it has none."""
    if coupling is None or key not in coupling:
        return "none"
    value = coupling[key]
    return str(sum(s["edges"] for s in value) if key == "siblings" else value)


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
