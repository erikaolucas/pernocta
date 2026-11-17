"""Two states of a project compared (ADR 0029 §2, ADR 0034 §2): what `status` and `diff`
report, and what a session's revisions (api.md §4.13) and writes (§7) report in part.

A state is a loaded project: the working tree, the project at a git revision
(`Session.at`), or None where the project doesn't exist, as at a commit from before it
did. The comparison is a function of the two, deterministic and sorted:

- **records** added, removed and changed, of the model, the project's templates and
  requirements, each change with its fields before and after;
- **lifecycle**: elements whose `lifecycle_status` changed;
- **findings** added and resolved, compared without lines, which shift with every edit;
- **coupling** (`pernocta.metrics`) on both sides, and the `requires` edges that moved it.

Scope, bindings, requirement coverage and invariants, which need each state's code, come
next (ADR 0034, step 5).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from pernocta.api import names, reading
from pernocta.api.results import Json, Ref, finding_json
from pernocta.authoring import NAMED, STEMS
from pernocta.metrics import Coupling, Edge, coupling, reachable
from pernocta.model.model import Model
from pernocta.problems import Finding
from pernocta.project import ProjectResult
from pernocta.requirements import BLOCK_BEGIN, BLOCK_END, Requirement
from pernocta.vocabulary import PROJECT


@dataclass(frozen=True)
class FieldChange:
    field: str
    before: Any  # as JSON; None where the field is absent
    after: Any


@dataclass(frozen=True)
class RecordChange:
    ref: Ref
    fields: tuple[FieldChange, ...]
    body: bool = False  # a requirement whose text changed outside its front matter

    def json(self) -> Json:
        found: Json = {
            "ref": self.ref.object(),
            "fields": [
                {"field": f.field, "before": f.before, "after": f.after} for f in self.fields
            ],
        }
        if self.ref.record_type == "requirement":
            found["body"] = self.body
        return found


@dataclass(frozen=True)
class Records:
    added: tuple[Ref, ...]
    changed: tuple[RecordChange, ...]
    removed: tuple[Ref, ...]

    def __bool__(self) -> bool:
        return bool(self.added or self.changed or self.removed)


@dataclass(frozen=True)
class LifecycleChange:
    ref: Ref
    before: str | None
    after: str | None


@dataclass(frozen=True)
class EdgeChange:
    """A `requires` edge added or removed, and the ordered pairs of elements it makes
    reachable on its side: those that would not be without it."""

    connection: Ref
    source: Ref
    target: Ref
    pairs: int

    def json(self) -> Json:
        return {
            "connection": self.connection.object(),
            "from": self.source.object(),
            "to": self.target.object(),
            "pairs": self.pairs,
        }


@dataclass(frozen=True)
class CouplingChange:
    before: Json | None  # `coupling_json` of each side; None where there is no project
    after: Json | None
    edges_added: tuple[EdgeChange, ...]
    edges_removed: tuple[EdgeChange, ...]
    cycles_formed: tuple[tuple[Ref, ...], ...]
    cycles_broken: tuple[tuple[Ref, ...], ...]

    def json(self) -> Json:
        return {
            "before": self.before,
            "after": self.after,
            "edges_added": [e.json() for e in self.edges_added],
            "edges_removed": [e.json() for e in self.edges_removed],
            "cycles_formed": [[r.object() for r in c] for c in self.cycles_formed],
            "cycles_broken": [[r.object() for r in c] for c in self.cycles_broken],
        }


@dataclass(frozen=True)
class Comparison:
    records: Records
    lifecycle: tuple[LifecycleChange, ...]
    findings_added: tuple[Finding, ...]
    findings_resolved: tuple[Finding, ...]
    coupling: CouplingChange

    def json(self) -> Json:
        records = self.records
        return {
            "records": {
                "added": [r.object() for r in records.added],
                "changed": [c.json() for c in records.changed],
                "removed": [r.object() for r in records.removed],
            },
            "lifecycle": [
                {"ref": c.ref.object(), "before": c.before, "after": c.after}
                for c in self.lifecycle
            ],
            "findings": {
                "added": [finding_json(f) for f in self.findings_added],
                "resolved": [finding_json(f) for f in self.findings_resolved],
            },
            "coupling": self.coupling.json(),
        }


def compare(base: ProjectResult | None, head: ProjectResult | None) -> Comparison:
    """What changed from `base` to `head`; None is a state without the project."""
    found, resolved = findings_difference(
        base.findings if base else (), head.findings if head else ()
    )
    return Comparison(
        records(base, head),
        _lifecycle(_model(base), _model(head)),
        found,
        resolved,
        _coupling(base, head),
    )


# ---- records


def records(base: ProjectResult | None, head: ProjectResult | None) -> Records:
    """Records added, changed and removed: the model's, then the project's templates', each
    by type and then by key; then requirements, by ID."""
    added: list[Ref] = []
    changed: list[RecordChange] = []
    removed: list[Ref] = []
    spaces = (
        ("model", _model(base), _model(head)),
        (PROJECT, _templates(base), _templates(head)),
    )
    for context, before, after in spaces:
        for record_type, stem in STEMS.items():
            was: Mapping[str, Any] = getattr(before, stem)
            now: Mapping[str, Any] = getattr(after, stem)
            for key in sorted(now.keys() - was.keys()):
                added.append(reading.reference(after, context, record_type, key))
            for key in sorted(now.keys() & was.keys()):
                if now[key] != was[key]:
                    fields = _fields(_table(record_type, was[key]), _table(record_type, now[key]))
                    ref = reading.reference(after, context, record_type, key)
                    changed.append(RecordChange(ref, fields))
            for key in sorted(was.keys() - now.keys()):
                removed.append(reading.reference(before, context, record_type, key))
    was_r, now_r = _requirements(base), _requirements(head)
    added += [_requirement(k) for k in sorted(now_r.keys() - was_r.keys())]
    for key in sorted(now_r.keys() & was_r.keys()):
        old, new = was_r[key], now_r[key]
        fields = _fields(dict(old.front_matter), dict(new.front_matter))
        body = _body(old.text) != _body(new.text)
        if fields or body:
            changed.append(RecordChange(_requirement(key), fields, body))
    removed += [_requirement(k) for k in sorted(was_r.keys() - now_r.keys())]
    return Records(tuple(added), tuple(changed), tuple(removed))


def _table(record_type: str, record: object) -> Json:
    if record_type in NAMED:
        return names.record_json(record_type, record)
    return reading.record_json(record_type, record)


def _fields(before: Json, after: Json) -> tuple[FieldChange, ...]:
    """The fields that differ, in the order the record's file has them."""
    order = [*after, *(key for key in before if key not in after)]
    return tuple(
        FieldChange(key, before.get(key), after.get(key))
        for key in order
        if before.get(key) != after.get(key)
    )


def _body(text: str) -> str:
    """A requirement's text without its front matter and its generated block, which
    pernocta writes from the model (record-format §7.2)."""
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") == "---"), 0)
    body: list[str] = []
    inside = False
    for line in lines[end + 1 :]:
        if line.strip() == BLOCK_BEGIN:
            inside = True
        if not inside:
            body.append(line)
        if line.strip() == BLOCK_END:
            inside = False
    return "\n".join(body)


def _requirement(key: str) -> Ref:
    return Ref(key, "requirement", "model", None)


# ---- lifecycle


def _lifecycle(before: Model, after: Model) -> tuple[LifecycleChange, ...]:
    changes: list[LifecycleChange] = []
    for key in sorted(before.elements.keys() & after.elements.keys()):
        old = before.elements[key].lifecycle_status
        new = after.elements[key].lifecycle_status
        if old != new:
            changes.append(
                LifecycleChange(reading.reference(after, "model", "element", key), old, new)
            )
    return tuple(changes)


# ---- findings


def findings_difference(
    before: Iterable[Finding], after: Iterable[Finding]
) -> tuple[tuple[Finding, ...], tuple[Finding, ...]]:
    """Findings added and resolved, compared without lines: they shift with every write."""

    def key(f: Finding) -> tuple[object, ...]:
        where = f.location
        return (f.code, f.severity, f.message, where.file, where.record, where.field)

    old, new = list(before), list(after)
    old_count, new_count = Counter(map(key, old)), Counter(map(key, new))
    added = _take(new, new_count - old_count, key)
    resolved = _take(old, old_count - new_count, key)
    return added, resolved


def _take(
    findings: list[Finding],
    wanted: Counter[tuple[object, ...]],
    key: Callable[[Finding], tuple[object, ...]],
) -> tuple[Finding, ...]:
    taken: list[Finding] = []
    for finding in findings:
        k = key(finding)
        if wanted[k] > 0:
            wanted[k] -= 1
            taken.append(finding)
    return tuple(taken)


# ---- coupling (ADR 0034 §7)


def coupling_of(project: ProjectResult) -> Coupling:
    return coupling(project.project.model, project.registry.kind_domain("connection"))


def coupling_json(measured: Coupling, model: Model) -> Json:
    """One state's coupling, as `check --stats`, `status` and `diff` give it."""
    return {
        "elements": len(measured.elements),
        "edges": len(measured.edges),
        "reachable_pairs": measured.reachable,
        "propagation_cost": measured.propagation_cost,
        "cycles": [[_element(model, e).object() for e in c] for c in measured.cycles],
    }


def _coupling(base: ProjectResult | None, head: ProjectResult | None) -> CouplingChange:
    before = coupling_of(base) if base else None
    after = coupling_of(head) if head else None
    old_edges = set(before.edges) if before else set[Edge]()
    new_edges = set(after.edges) if after else set[Edge]()
    old_cycles = set(before.cycles) if before else set[tuple[str, ...]]()
    new_cycles = set(after.cycles) if after else set[tuple[str, ...]]()
    return CouplingChange(
        before=coupling_json(before, _model(base)) if before else None,
        after=coupling_json(after, _model(head)) if after else None,
        edges_added=_edge_changes(after, _model(head), new_edges - old_edges),
        edges_removed=_edge_changes(before, _model(base), old_edges - new_edges),
        cycles_formed=tuple(_cycle(_model(head), c) for c in sorted(new_cycles - old_cycles)),
        cycles_broken=tuple(_cycle(_model(base), c) for c in sorted(old_cycles - new_cycles)),
    )


def _edge_changes(
    measured: Coupling | None, model: Model, edges: set[Edge]
) -> tuple[EdgeChange, ...]:
    if measured is None:
        return ()
    everything = reachable(measured.elements, measured.edges)
    changes: list[EdgeChange] = []
    for edge in sorted(edges):
        without = reachable(measured.elements, (e for e in measured.edges if e != edge))
        changes.append(
            EdgeChange(
                reading.reference(model, "model", "connection", edge.connection),
                _element(model, edge.source),
                _element(model, edge.target),
                len(everything - without),
            )
        )
    return tuple(changes)


def _cycle(model: Model, members: tuple[str, ...]) -> tuple[Ref, ...]:
    return tuple(_element(model, e) for e in members)


def _element(model: Model, key: str) -> Ref:
    return reading.reference(model, "model", "element", key)


# ---- states


def _model(project: ProjectResult | None) -> Model:
    return project.project.model if project else Model()


def _templates(project: ProjectResult | None) -> Model:
    return project.project.templates if project else Model()


def _requirements(project: ProjectResult | None) -> Mapping[str, Requirement]:
    return project.project.requirements if project else {}
