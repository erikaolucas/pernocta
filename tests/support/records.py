"""Records written for a test's setup through the core (`pernocta.authoring`, the store),
not through the authoring slice, so a slice's tests depend on no other slice (ADR 0034 §8).

Fields are given as `create` takes them, references by path or ID. Nothing is checked
beyond what a record's own fields must be: setting up is not authoring.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from pernocta import api, authoring
from pernocta.api import names, reading
from pernocta.model.ids import new_id
from pernocta.model.names import selected_kind
from pernocta.project import ProjectResult
from pernocta.store import ModelStore
from pernocta.store.specs import KIND, TYPE, RecordSpec

_REFERENCES = {
    "element": ("parent",),
    "port": ("element",),
    "connection": ("from", "to"),
    "invariant": ("from", "to", "within", "unless_through"),
    "view": ("of", "elements", "expanded", "hidden"),
}
_PREFIX = {"element": "E", "port": "P", "connection": "C", "invariant": "I", "view": "V"}


def add(session: api.Session, record_type: str, fields: Mapping[str, object]) -> str:
    """Write a new record of the model; returns its ID, or a kind's or type's name."""
    project = session.load()
    model = project.project.model
    table = _resolved(project, record_type, fields)
    if record_type not in authoring.NAMED:
        taken = {*model.elements, *model.ports, *model.connections, *model.invariants}
        taken |= {*model.instances, *model.views}
        table = {"id": new_id(_PREFIX[record_type], taken), **table}  # pyright: ignore[reportArgumentType]
    record = authoring.build(_spec(record_type), table)
    _save(session, authoring.put(model, record_type, record))
    return authoring.key_of(record_type, record)


def change(session: api.Session, ref: str, **fields: object) -> None:
    """Set some fields of a record of the model."""
    project = session.load()
    target = reading.resolve(project, ref)
    model = project.project.model
    record = reading.lookup(model, target.record_type, target.id)
    if target.record_type in authoring.NAMED:
        table = names.record_json(target.record_type, record)
    else:
        table = reading.record_json(target.record_type, record)
    table |= _resolved(project, target.record_type, fields)
    record = authoring.build(_spec(target.record_type), table)
    _save(session, authoring.put(model, target.record_type, record))


def canonical(session: api.Session) -> bool:
    """Whether every model, template and requirement file is as pernocta writes it."""
    store = ModelStore(session.dir)
    loaded = store.load()
    return store.changes(loaded.model, loaded.templates) == {}


def rewrite(session: api.Session) -> None:
    """Every file in canonical form, generated blocks included, as `format` leaves them."""
    store = ModelStore(session.dir)
    loaded = store.load()
    store.save(loaded.model, loaded.templates)
    session.refresh()


def _save(session: api.Session, model: Any) -> None:
    ModelStore(session.dir).save(model)
    session.refresh()


def _spec(record_type: str) -> RecordSpec:
    if record_type in authoring.NAMED:
        return KIND if record_type == "kind" else TYPE
    return reading.SPECS[record_type]


def _resolved(
    project: ProjectResult, record_type: str, fields: Mapping[str, object]
) -> dict[str, Any]:
    def one(value: object) -> object:
        if not isinstance(value, str) or selected_kind(value) is not None:
            return value
        return reading.resolve(project, value).id

    table = dict[str, Any](fields)
    for name in _REFERENCES.get(record_type, ()):
        value = table.get(name)
        if isinstance(value, list):
            table[name] = [one(v) for v in cast(list[object], value)]
        elif value is not None:
            table[name] = one(value)
    return table
