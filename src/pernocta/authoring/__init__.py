"""Changes to a model (api.md §4.9), as pure functions: a model in, a changed model out.

The API resolves references and checks arguments, these functions make the change, and
the store writes it. Keeping the three apart leaves room for the working store (ADR 0001)
between the API and the files. Nothing here reads or writes a file.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from pernocta.model.model import Model
from pernocta.model.records import TemplateEntry, View
from pernocta.store.codecs import parse_fields
from pernocta.store.specs import RecordSpec

STEMS = {
    "element": "elements",
    "port": "ports",
    "connection": "connections",
    "invariant": "invariants",
    "instance": "instances",
    "view": "views",
    "kind": "kinds",  # keyed by name: the project's own kinds and types
    "type": "types",
}
NAMED = frozenset({"kind", "type"})


def key_of(record_type: str, record: Any) -> str:
    return record.name if record_type in NAMED else record.id


class FieldErrors(ValueError):
    """Fields that don't make a valid record: (field or None, message) pairs."""

    def __init__(self, errors: list[tuple[str | None, str]]) -> None:
        super().__init__("; ".join(f"{f}: {m}" if f else m for f, m in errors))
        self.errors = errors


def build(spec: RecordSpec, table: Mapping[str, object]) -> Any:
    """A record from its table, as a model file holds it. Raises FieldErrors."""
    kwargs, errors = parse_fields(table, spec.fields, spec.dotted)
    if errors:
        raise FieldErrors(errors)
    record = spec.cls(**kwargs)
    if spec.validate is not None and (message := spec.validate(record)) is not None:
        raise FieldErrors([(None, message)])
    return record


def put(model: Model, record_type: str, record: Any) -> Model:
    """The model with `record` added, or replacing the record with its ID."""
    stem = STEMS[record_type]
    records = dict[str, Any](getattr(model, stem))
    records[key_of(record_type, record)] = record
    return replace(model, **{stem: records})


def in_template(model: Model, key: str, template: str) -> Model:
    """A template context with `key`, a new top-level element or instance, in `template`
    (ADR 0026 §2). Every other record belongs to its top-level element's template."""
    return replace(model, template_of={**model.template_of, key: template})


def drop(model: Model, records: Iterable[tuple[str, str]]) -> Model:
    """The model without the given (record type, ID) records."""
    changed: dict[str, dict[str, Any]] = {}
    for record_type, key in records:
        stem = STEMS[record_type]
        table = changed.setdefault(stem, dict[str, Any](getattr(model, stem)))
        table.pop(key, None)
    return replace(model, **changed)


def owned(model: Model, record_type: str, key: str) -> list[tuple[str, str]]:
    """A record with what can't exist without it: an element's ports and the views of it
    (ADR 0021 §1), and a port's connections. The record comes first."""
    found = [(record_type, key)]
    if record_type == "element":
        found += [
            ("view", v.id) for v in sorted(model.views.values(), key=lambda v: v.id) if v.of == key
        ]
    ports = list(model.ports_of(key)) if record_type == "element" else []
    if record_type == "port":
        ports = [key]
    found += [("port", p) for p in ports if p != key]
    port_set = set(ports)
    found += [
        ("connection", c.id)
        for c in sorted(model.connections.values(), key=lambda c: c.id)
        if c.from_port in port_set or c.to_port in port_set
    ]
    return found


def out_of_views(model: Model, removed: set[str]) -> tuple[Model, list[str]]:
    """The model with removed elements taken out of every view that names them."""
    changed: dict[str, View] = {}
    for view in sorted(model.views.values(), key=lambda v: v.id):
        if view.of in removed:
            continue
        kept = replace(
            view,
            elements=view.elements - removed,
            expanded=view.expanded - removed,
            hidden=view.hidden - removed,
        )
        if kept != view:
            changed[view.id] = kept
    if not changed:
        return model, []
    return replace(model, views={**model.views, **changed}), sorted(changed)


@dataclass(frozen=True)
class Referrer:
    record_type: str
    key: str
    field: str
    target: str  # the ID it refers to


def referrers(model: Model, targets: set[str], owner: str | None = None) -> list[Referrer]:
    """Records of `model` that refer to any of `targets`. With `owner`, `templates`
    entries whose `of` names `<owner>:<target>` count too."""
    found: list[Referrer] = []

    def check(record_type: str, key: str, field: str, values: Iterable[str]) -> None:
        for value in sorted(set(values) & targets):
            found.append(Referrer(record_type, key, field, value))

    def entries(record_type: str, key: str, templates: frozenset[TemplateEntry]) -> None:
        check(record_type, key, "templates", (e.instance for e in templates))
        if owner is not None:
            named = (e.of.partition(":")[2] for e in templates if e.of.startswith(f"{owner}:"))
            check(record_type, key, "templates", named)

    for e in model.elements.values():
        check("element", e.id, "parent", [e.parent] if e.parent else [])
        entries("element", e.id, e.templates)
    for p in model.ports.values():
        check("port", p.id, "element", [p.element])
        entries("port", p.id, p.templates)
    for c in model.connections.values():
        check("connection", c.id, "from", [c.from_port])
        check("connection", c.id, "to", [c.to_port])
        entries("connection", c.id, c.templates)
    for i in model.invariants.values():
        check("invariant", i.id, "from", i.from_refs)
        check("invariant", i.id, "to", i.to_refs)
        check("invariant", i.id, "within", i.within)
        check("invariant", i.id, "unless_through", i.unless_through)
        entries("invariant", i.id, i.templates)
    for v in model.views.values():
        check("view", v.id, "elements", v.elements)
        check("view", v.id, "of", [v.of] if v.of else [])
        check("view", v.id, "expanded", v.expanded)
        check("view", v.id, "hidden", v.hidden)
    return sorted(found, key=lambda r: (r.key, r.field, r.target))
