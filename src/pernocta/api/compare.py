"""Two states of a project compared (ADR 0029 §2, ADR 0034 §2): what `status` and `diff`
report, and what a session's revisions (api.md §4.13) and writes (§7) report in part.

A state (`pernocta.api.states`) is a loaded project, with its code read: the working tree,
the project at a git revision (`Session.at`), or none where the project doesn't exist, as at
a commit from before it did. The comparison is a function of the two, deterministic and
sorted:

- **records** added, removed and changed, of the model, the project's templates and
  requirements, each change with its fields before and after;
- **lifecycle**: elements whose `lifecycle_status` changed;
- **findings** added and resolved, compared without lines, which shift with every edit;
- **coupling** (`pernocta.metrics`) on both sides, and the `requires` edges that moved it:
  over the declared connections, and over the imports lifted to elements (`extracted`),
  with the undeclared edges (D2);
- **scope**: the elements on both sides whose bound code changed, and the changed files a
  language pack includes that no element binds;
- **bindings** an element has on both sides that start or stop resolving, or name other
  code;
- **requirements** whose coverage changed: what satisfies them, and their sections;
- **invariants** whose status changed, or whose kind's graph gained or lost an edge.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from pernocta.api import names, reading
from pernocta.api.results import Json, Ref, finding_json
from pernocta.api.states import Bound, State, Unit
from pernocta.authoring import NAMED, STEMS
from pernocta.code.index import glob_regex
from pernocta.metrics import Coupling, Edge, coupling, extracted_coupling, reachable
from pernocta.model.model import Model
from pernocta.problems import Finding, Severity
from pernocta.project import ProjectResult
from pernocta.requirements import Requirement, parts
from pernocta.sets.logic import Answer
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

    connection: Ref | None  # None: lifted imports
    source: Ref
    target: Ref
    pairs: int

    def json(self) -> Json:
        return {
            "connection": None if self.connection is None else self.connection.object(),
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


def _unit_json(unit: Unit) -> Json:
    return {"file": unit.file, "symbol": unit.symbol}


@dataclass(frozen=True)
class ScopeChange:
    """An element whose bound code changed, and the files it changed in."""

    ref: Ref
    files: tuple[str, ...]


@dataclass(frozen=True)
class Scope:
    elements: tuple[ScopeChange, ...]
    unmapped: tuple[str, ...]  # changed files a language pack includes and no element binds

    def json(self) -> Json:
        return {
            "elements": [{"ref": c.ref.object(), "files": list(c.files)} for c in self.elements],
            "unmapped": list(self.unmapped),
        }


@dataclass(frozen=True)
class BindingChange:
    ref: Ref  # the element
    binding: str
    before: str | None  # whether it resolves: `yes`, `no`, `unknown`; None: nothing can tell
    after: str | None
    added: tuple[Unit, ...]  # code it names now and didn't
    removed: tuple[Unit, ...]

    def json(self) -> Json:
        return {
            "ref": self.ref.object(),
            "binding": self.binding,
            "before": self.before,
            "after": self.after,
            "added": [_unit_json(u) for u in self.added],
            "removed": [_unit_json(u) for u in self.removed],
        }


@dataclass(frozen=True)
class Satisfier:
    ref: Ref  # an element or an invariant
    section: str | None

    def json(self) -> Json:
        return {"ref": self.ref.object(), "section": self.section}


@dataclass(frozen=True)
class CoverageChange:
    ref: Ref  # the requirement
    satisfied_by_added: tuple[Satisfier, ...]
    satisfied_by_removed: tuple[Satisfier, ...]
    sections_added: tuple[str, ...]  # heading slugs
    sections_removed: tuple[str, ...]

    def json(self) -> Json:
        return {
            "ref": self.ref.object(),
            "satisfied_by_added": [s.json() for s in self.satisfied_by_added],
            "satisfied_by_removed": [s.json() for s in self.satisfied_by_removed],
            "sections_added": list(self.sections_added),
            "sections_removed": list(self.sections_removed),
        }


@dataclass(frozen=True)
class InvariantChange:
    ref: Ref
    kind: str
    before: str | None  # `holds`, `possibly violated`, `violated`; None: not on that side
    after: str | None
    edges_added: tuple[Ref, ...]  # connections that became edges of its kind's graph
    edges_removed: tuple[Ref, ...]

    def json(self) -> Json:
        return {
            "ref": self.ref.object(),
            "kind": self.kind,
            "before": self.before,
            "after": self.after,
            "edges_added": [r.object() for r in self.edges_added],
            "edges_removed": [r.object() for r in self.edges_removed],
        }


@dataclass(frozen=True)
class Comparison:
    records: Records
    lifecycle: tuple[LifecycleChange, ...]
    findings_added: tuple[Finding, ...]
    findings_resolved: tuple[Finding, ...]
    coupling: CouplingChange
    extracted: CouplingChange
    scope: Scope
    bindings: tuple[BindingChange, ...]
    requirements: tuple[CoverageChange, ...]
    invariants: tuple[InvariantChange, ...]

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
            "extracted": self.extracted.json(),
            "scope": self.scope.json(),
            "bindings": [c.json() for c in self.bindings],
            "requirements": [c.json() for c in self.requirements],
            "invariants": [c.json() for c in self.invariants],
        }


def compare(base: State, head: State) -> Comparison:
    """What changed from `base` to `head` (`pernocta.api.states.state`)."""
    old, new = base.project, head.project
    found, resolved = findings_difference(old.findings if old else (), new.findings if new else ())
    return Comparison(
        records(old, new),
        _lifecycle(_model(old), _model(new)),
        found,
        resolved,
        _coupling(old, new),
        _coupling(old, new, extracted=True),
        _scope(base, head),
        _bindings(base, head),
        _coverage(old, new),
        _invariants(old, new),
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
        body = parts(old.text)[1] != parts(new.text)[1]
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
    """Coupling over the declared `requires` connections."""
    return coupling(project.project.model, project.registry.kind_domain("connection"))


def extracted_of(project: ProjectResult) -> Coupling | None:
    """Coupling over the imports lifted to elements; None when no import was read."""
    extracted = project.extracted
    if extracted is None or not extracted.read:
        return None
    return extracted_coupling(project.project.model, extracted.edges())


def coupling_json(measured: Coupling, project: ProjectResult, extracted: bool = False) -> Json:
    """One state's coupling, as `check --stats`, `status` and `diff` give it. The extracted
    graph's says how many of its edges are undeclared (D2)."""
    model = project.project.model
    parents = Counter(model.elements[e.source].parent for e in measured.siblings)
    found: Json = {
        "elements": len(measured.elements),
        "edges": len(measured.edges),
        "reachable_pairs": measured.reachable,
        "propagation_cost": measured.propagation_cost,
        "cycles": [[_element(model, e).object() for e in c] for c in measured.cycles],
        "siblings": [
            {"parent": None if p is None else _element(model, p).object(), "edges": n}
            for p, n in sorted(parents.items(), key=lambda pn: model.path(pn[0] or "") or "")
        ],
    }
    if extracted:
        found["undeclared"] = sum(1 for f in project.findings if f.code == "D2")
    return found


def _coupling(
    base: ProjectResult | None, head: ProjectResult | None, extracted: bool = False
) -> CouplingChange:
    measure = extracted_of if extracted else coupling_of
    before = measure(base) if base else None
    after = measure(head) if head else None
    old_edges = set(before.edges) if before else set[Edge]()
    new_edges = set(after.edges) if after else set[Edge]()
    old_cycles = set(before.cycles) if before else set[tuple[str, ...]]()
    new_cycles = set(after.cycles) if after else set[tuple[str, ...]]()
    return CouplingChange(
        before=coupling_json(before, base, extracted) if before and base else None,
        after=coupling_json(after, head, extracted) if after and head else None,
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
                None
                if edge.connection is None
                else reading.reference(model, "model", "connection", edge.connection),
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


# ---- scope and bindings


def _scope(base: State, head: State) -> Scope:
    before, after = _model(base.project), _model(head.project)
    elements: list[ScopeChange] = []
    for key in sorted(before.elements.keys() & after.elements.keys()):
        old, new = base.units(key), head.units(key)
        changed = {u for u in old.keys() & new.keys() if old[u] != new[u]}
        if before.elements[key].binds == after.elements[key].binds:
            changed |= old.keys() ^ new.keys()  # code that appeared or went, not a binding
        if changed:
            files = tuple(sorted({u.file for u in changed}))
            elements.append(ScopeChange(reading.reference(after, "model", "element", key), files))
    changed_files = {
        f for f in base.files.keys() | head.files.keys() if base.files.get(f) != head.files.get(f)
    }
    bound = {u.file for state in (base, head) for b in state.bindings.values() for u in b.units}
    project = head.project or base.project
    excluded = [glob_regex(g) for g in project.project.config.unmapped_exclude] if project else []
    unmapped = sorted(f for f in changed_files - bound if not any(p.fullmatch(f) for p in excluded))
    return Scope(tuple(elements), tuple(unmapped))


def _bindings(base: State, head: State) -> tuple[BindingChange, ...]:
    after = _model(head.project)
    changes: list[BindingChange] = []
    for element, binding in sorted(base.bindings.keys() & head.bindings.keys()):
        old: Bound = base.bindings[element, binding]
        new: Bound = head.bindings[element, binding]
        added = tuple(sorted(new.units.keys() - old.units.keys()))
        removed = tuple(sorted(old.units.keys() - new.units.keys()))
        if old.resolves != new.resolves or added or removed:
            ref = reading.reference(after, "model", "element", element)
            changes.append(BindingChange(ref, binding, old.resolves, new.resolves, added, removed))
    return tuple(changes)


# ---- requirements


def _coverage(base: ProjectResult | None, head: ProjectResult | None) -> tuple[CoverageChange, ...]:
    was_r, now_r = _requirements(base), _requirements(head)
    old, new = _satisfiers(base), _satisfiers(head)
    changes: list[CoverageChange] = []
    for key in sorted(was_r.keys() | now_r.keys()):
        was, now = old.get(key, {}), new.get(key, {})
        before_sections = {h.slug for h in was_r[key].headings} if key in was_r else set[str]()
        after_sections = {h.slug for h in now_r[key].headings} if key in now_r else set[str]()
        change = CoverageChange(
            _requirement(key),
            tuple(now[k] for k in sorted(now.keys() - was.keys())),
            tuple(was[k] for k in sorted(was.keys() - now.keys())),
            tuple(sorted(after_sections - before_sections)),
            tuple(sorted(before_sections - after_sections)),
        )
        if any(
            (
                change.satisfied_by_added,
                change.satisfied_by_removed,
                change.sections_added,
                change.sections_removed,
            )
        ):
            changes.append(change)
    return tuple(changes)


def _satisfiers(
    project: ProjectResult | None,
) -> dict[str, dict[tuple[str, str], Satisfier]]:
    """Requirement ID → (record ID, section) → what satisfies it there."""
    model = _model(project)
    found: dict[str, dict[tuple[str, str], Satisfier]] = {}
    records: list[tuple[str, Any]] = [
        *(("element", e) for e in model.elements.values()),
        *(("invariant", i) for i in model.invariants.values()),
    ]
    for record_type, record in records:
        for satisfied in record.satisfies:
            key, _, section = satisfied.partition("#")
            ref = reading.reference(model, "model", record_type, record.id)
            found.setdefault(key, {})[record.id, section] = Satisfier(ref, section or None)
    return found


# ---- invariants


def _invariants(
    base: ProjectResult | None, head: ProjectResult | None
) -> tuple[InvariantChange, ...]:
    before, after = _model(base), _model(head)
    old_status, new_status = _statuses(base), _statuses(head)
    old_edges: dict[str, frozenset[str]] = {}
    new_edges: dict[str, frozenset[str]] = {}
    changes: list[InvariantChange] = []
    for key in sorted(before.invariants.keys() | after.invariants.keys()):
        invariant = after.invariants.get(key) or before.invariants[key]
        kind = invariant.kind
        if kind not in new_edges:
            old_edges[kind], new_edges[kind] = _edges(base, kind), _edges(head, kind)
        added = new_edges[kind] - old_edges[kind]
        removed = old_edges[kind] - new_edges[kind]
        was = old_status.get(key) if key in before.invariants else None
        now = new_status.get(key) if key in after.invariants else None
        if was != now or added or removed:
            model = after if key in after.invariants else before
            changes.append(
                InvariantChange(
                    reading.reference(model, "model", "invariant", key),
                    kind,
                    was,
                    now,
                    tuple(
                        reading.reference(after, "model", "connection", c) for c in sorted(added)
                    ),
                    tuple(
                        reading.reference(before, "model", "connection", c) for c in sorted(removed)
                    ),
                )
            )
    return tuple(changes)


def _statuses(project: ProjectResult | None) -> dict[str, str]:
    """Each invariant of the model as G10, on the model, and D10, on the code, grade it:
    `violated`, `possibly violated`, or `holds` when no path breaks it."""
    if project is None:
        return {}
    found = {key: "holds" for key in project.project.model.invariants}
    for finding in project.findings:
        record = finding.location.record
        if finding.code not in ("G10", "D10") or record not in found:
            continue
        if finding.severity is Severity.ERROR:
            found[record] = "violated"
        elif found[record] == "holds":
            found[record] = "possibly violated"
    return found


def _edges(project: ProjectResult | None, kind: str) -> frozenset[str]:
    """The connections of the model that are, or may be, edges of `kind`'s graph."""
    if project is None:
        return frozenset()
    domain = project.registry.kind_domain("connection")
    found: set[str] = set()
    for connection in project.project.model.connections.values():
        may = connection.kinds.may  # at least its `must` kinds; None: any kind
        if may is None or domain.has(domain.close(may), kind) is not Answer.NO:
            found.add(connection.id)
    return frozenset(found)


# ---- states


def _model(project: ProjectResult | None) -> Model:
    return project.project.model if project else Model()


def _templates(project: ProjectResult | None) -> Model:
    return project.project.templates if project else Model()


def _requirements(project: ProjectResult | None) -> Mapping[str, Requirement]:
    return project.project.requirements if project else {}
