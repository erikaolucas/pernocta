"""Writing records (api.md §4.9): `create`, `update` and `remove`.

Each loads the project, resolves the references it is given, makes the change with
`pernocta.authoring`, checks the changed project in memory, and only then hands the files
to the store, which refuses if any changed meanwhile (api.md §7).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any, cast

from pernocta import authoring
from pernocta.api.errors import InvalidChange, StaleWrite, UnknownReference, UsageError
from pernocta.api.results import Ref, WriteResult
from pernocta.authoring import instances
from pernocta.model.ids import new_id
from pernocta.model.model import Model
from pernocta.project import ProjectResult, load_project
from pernocta.store import LoadError, ModelStore
from pernocta.store.problems import Finding, Location, Problem
from pernocta.store.specs import TEMPLATE_SPECS, RecordSpec
from pernocta.store.store import StaleFiles
from pernocta.vocabulary import PROJECT

if TYPE_CHECKING:
    from pernocta.api.session import Session

type Json = dict[str, Any]

# Fields that refer to other records, and what they must refer to (None: element or port).
_REFERENCES: dict[str, dict[str, str | None]] = {
    "element": {"parents": "element"},
    "port": {"element": "element"},
    "connection": {"from": "port", "to": "port"},
    "invariant": {"from": None, "to": None, "within": None, "unless_through": None},
    "view": {"elements": "element"},
}
_PREFIX = {"element": "E", "port": "P", "connection": "C", "invariant": "I", "view": "V"}
_CONTEXTS = ("model", PROJECT)


def create(
    session: Session, record_type: str, fields: Mapping[str, object], context: str
) -> WriteResult:
    spec = _spec(session, record_type, context)
    if "id" in fields:
        raise UsageError("a new record's `id` is assigned by pernocta: leave it out")
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    model, templates = project.project.model, project.project.templates
    resolver = _Resolver(session, project, context)
    table = resolver.fields(record_type, fields)
    taken = _ids(model) | _ids(templates)
    key = new_id(_PREFIX[record_type], taken)  # pyright: ignore[reportArgumentType]
    record = _build(spec, {"id": key, **table})
    space = authoring.put(resolver.space, record_type, record)
    return _commit(session, project, context, space, created=[(record_type, key)])


def update(
    session: Session, ref: str, set_fields: Mapping[str, object], unset: Iterable[str]
) -> WriteResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    target = session._resolve(project, ref)  # pyright: ignore[reportPrivateUsage]
    spec = _spec(session, target.record_type, target.context)
    unset = list(unset)
    for name in [*set_fields, *unset]:
        if name == "id":
            raise UsageError("a record's `id` never changes")
    known = {f.key for f in spec.fields} | {d.key for d in spec.dotted}
    for name in unset:
        if name not in known:
            raise UsageError(f"{target.record_type} records have no field {name!r}")
        if name in set_fields:
            raise UsageError(f"{name!r} is both set and unset")
    resolver = _Resolver(session, project, target.context)
    from pernocta.api.session import record_json

    table = record_json(target.record_type, _record(resolver.space, target))
    for name in unset:
        table.pop(name, None)
    table.update(resolver.fields(target.record_type, set_fields))
    record = _build(spec, table)
    space = authoring.put(resolver.space, target.record_type, record)
    return _commit(
        session, project, target.context, space, updated=[(target.record_type, target.id)]
    )


def remove(session: Session, ref: str) -> WriteResult:
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    target = session._resolve(project, ref)  # pyright: ignore[reportPrivateUsage]
    _spec(session, target.record_type, target.context)
    resolver = _Resolver(session, project, target.context)
    space = resolver.space
    going = authoring.owned(space, target.record_type, target.id)
    ids = {key for _, key in going}
    # In the project's templates, records also follow a template through `of`: in the
    # model, and in other templates (meta-templates, ADR 0017).
    owner = PROJECT if target.context == PROJECT else None
    holding = [
        (target.context, r) for r in authoring.referrers(space, ids, owner) if r.key not in ids
    ]
    if owner is not None:
        holding += [("model", r) for r in authoring.referrers(project.project.model, ids, owner)]
    holding = list(dict.fromkeys(holding))
    if holding:
        problems = [
            Problem(
                _locate(project, context, r.record_type, r.key, r.field),
                f"{r.record_type} {r.key} refers to {r.target} in `{r.field}`",
            )
            for context, r in holding
        ]
        count = len(problems)
        raise InvalidChange(
            f"{target.summary()} can't be removed: {count} reference{'s' * (count != 1)} "
            "to what it would remove",
            problems,
        )
    removed = [_ref(session, project, target.context, t, k) for t, k in going]
    changed = authoring.drop(space, going)
    return _commit(session, project, target.context, changed, removed=removed)


def use_template(
    session: Session,
    template: str,
    name: str,
    parents: Iterable[str],
    assign: Mapping[str, str],
    copy: bool,
    context: str,
) -> WriteResult:
    _spec(session, "element", context)
    project = session._load()  # pyright: ignore[reportPrivateUsage]
    root = session._resolve(project, template)  # pyright: ignore[reportPrivateUsage]
    if root.context == "model" or root.record_type != "element":
        raise UsageError(f"{template!r} isn't a template root: an element of a template context")
    template_model = project.registry.templates[root.context].model
    resolver = _Resolver(session, project, context)
    assigned: dict[str, str] = {}
    for key, value in assign.items():
        template_key = _template_part(session, project, template_model, root, key)
        part = _record_type(template_key)
        assigned[template_key] = resolver.one(value, part, "assign")
    parent_ids = frozenset(resolver.one(p, "element", "parents") for p in parents)
    taken = _ids(project.project.model) | _ids(project.project.templates)

    def fresh(prefix: str) -> str:
        key = new_id(prefix, taken)  # pyright: ignore[reportArgumentType]
        taken.add(key)
        return key

    try:
        instance = instances.instantiate(
            resolver.space,
            template_model,
            root.context,
            root.id,
            name,
            parent_ids,
            assigned,
            copy,
            fresh,
        )
    except instances.InstanceError as error:
        raise UsageError(str(error)) from error
    # The new records' fields are checked as any created record's are.
    from pernocta.api.session import record_json

    for record_type, key in instance.created:
        record = _record(instance.model, Ref(key, record_type, context, None))
        _build(_spec(session, record_type, context), record_json(record_type, record))
    return _commit(
        session,
        project,
        context,
        instance.model,
        created=instance.created,
        updated=instance.updated,
    )


def _record_type(key: str) -> str:
    return {"E": "element", "P": "port", "C": "connection"}.get(key[0], "element")


def _template_part(
    session: Session, project: ProjectResult, template: Model, root: Ref, key: str
) -> str:
    """A template record named by a template reference, a bare ID, or a path from the
    template root: `caller`, `caller.part`, `caller:out` for a port."""
    text = key.strip()
    if ":" in text and _TEMPLATE_OF.fullmatch(text) and text.split(":")[0] == root.context:
        return session._resolve(project, text).id  # pyright: ignore[reportPrivateUsage]
    if re.fullmatch(r"[EPCepc]-[0-9A-Za-z]{8}", text):
        return session._resolve(project, f"{root.context}:{text}").id  # pyright: ignore[reportPrivateUsage]
    path, _, port_name = text.partition(":")
    current = root.id
    for step in path.split("."):
        matches = [c for c in template.children(current) if template.elements[c].name == step]
        if len(matches) != 1:
            raise UnknownReference(key, f"one element {step!r} in the template {root.id}")
        current = matches[0]
    if not port_name:
        return current
    for port_id in template.ports_of(current):
        if template.ports[port_id].name == port_name:
            return port_id
    raise UnknownReference(key, f"a port {port_name!r} in the template {root.id}")


# ---- committing


def _commit(
    session: Session,
    project: ProjectResult,
    context: str,
    space: Model,
    created: Iterable[tuple[str, str]] = (),
    updated: Iterable[tuple[str, str]] = (),
    removed: Iterable[Ref] = (),
) -> WriteResult:
    """Check the changed project in memory, then write it (api.md §7)."""
    store = ModelStore(session.dir)
    if context == "model":
        changes = store.changes(space)
    else:
        changes = store.changes(project.project.model, space)
    try:
        with session._memos():  # pyright: ignore[reportPrivateUsage]
            after = load_project(session.dir, session.packs_dir, overrides=changes)
    except LoadError as error:
        raise InvalidChange(
            "the change would leave the project unable to load, so nothing was written",
            error.problems,
        ) from error
    try:
        files = store.write(changes, expected=project.project.files)
    except StaleFiles as error:
        raise StaleWrite([f.as_posix() for f in error.files]) from error
    added, resolved = findings_difference(project.findings, after.findings)
    session.refresh()  # the write is a revision at once (api.md §4.13)
    return WriteResult(
        created=tuple(_ref(session, after, context, t, k) for t, k in created),
        updated=tuple(_ref(session, after, context, t, k) for t, k in updated),
        removed=tuple(removed),
        files=tuple(f.as_posix() for f in files),
        findings_added=added,
        findings_resolved=resolved,
        revision=session._revisions.number,  # pyright: ignore[reportPrivateUsage]
    )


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
    findings: list[Finding], wanted: Counter[tuple[object, ...]], key: Any
) -> tuple[Finding, ...]:
    taken: list[Finding] = []
    for finding in findings:
        k = key(finding)
        if wanted[k] > 0:
            wanted[k] -= 1
            taken.append(finding)
    return tuple(taken)


# ---- helpers


def _spec(session: Session, record_type: str, context: str) -> RecordSpec:
    from pernocta.api.session import SPECS

    if record_type not in SPECS:
        raise UsageError(f"no record type {record_type!r}: one of {', '.join(SPECS)}")
    if context not in _CONTEXTS:
        raise UsageError(
            f"records are written to the model or the project's templates ({PROJECT}), "
            f"not {context!r}: pernocta never writes pack files"
        )
    if context == PROJECT:
        return next(s for s in TEMPLATE_SPECS if s.type == record_type)
    return SPECS[record_type]


def _build(spec: RecordSpec, table: Mapping[str, object]) -> Any:
    try:
        return authoring.build(spec, table)
    except authoring.FieldErrors as error:
        raise UsageError(f"not a valid {spec.type}: {error}") from error


def _ids(model: Model) -> set[str]:
    return {
        *model.elements,
        *model.ports,
        *model.connections,
        *model.invariants,
        *model.views,
    }


def _record(model: Model, ref: Ref) -> Any:
    return cast(Mapping[str, Any], getattr(model, authoring.STEMS[ref.record_type]))[ref.id]


def _ref(session: Session, project: ProjectResult, context: str, record_type: str, key: str) -> Ref:
    model = project.project.model if context == "model" else project.project.templates
    return session._ref(model, context, record_type, key)  # pyright: ignore[reportPrivateUsage]


def _locate(
    project: ProjectResult, context: str, record_type: str, key: str, field: str
) -> Location:
    load = project.project
    found = (
        load.locate(record_type, key)
        if context == "model"
        else load.locate_template(record_type, key)
    )
    return Location(found.file, found.line, key, field)


_TEMPLATE_OF = re.compile(r"([a-z][a-z0-9_]*):(.+)")


class _Resolver:
    """Turns the references in given fields into IDs, within one context."""

    def __init__(self, session: Session, project: ProjectResult, context: str) -> None:
        self.session = session
        self.project = project
        self.context = context
        self.space = project.project.model if context == "model" else project.project.templates

    def fields(self, record_type: str, fields: Mapping[str, object]) -> Json:
        table: Json = dict(fields)
        for name, wanted in _REFERENCES[record_type].items():
            value = table.get(name)
            if isinstance(value, str):
                table[name] = self.one(value, wanted, name)
            elif isinstance(value, list):
                table[name] = [
                    self.one(v, wanted, name) if isinstance(v, str) else v
                    for v in cast(list[object], value)
                ]
        positions = table.get("positions")
        if record_type == "view" and isinstance(positions, list):
            table["positions"] = [
                self._entry(p, "element", "element") for p in cast(list[object], positions)
            ]
        entries = table.get("templates")
        if isinstance(entries, list):
            table["templates"] = [self._template_entry(e) for e in cast(list[object], entries)]
        return table

    def one(self, ref: str, wanted: str | None, field: str) -> str:
        """One reference, as an ID of this context."""
        session, project = self.session, self.project
        text = ref.strip()
        if self.context != "model" and not text.startswith(f"{self.context}:"):
            text = f"{self.context}:{text}"
        resolved = session._resolve(project, text)  # pyright: ignore[reportPrivateUsage]
        if resolved.context != self.context:
            where = "the model" if self.context == "model" else f"{self.context}'s templates"
            raise UsageError(f"`{field}`: {ref!r} isn't in {where}")
        allowed = (wanted,) if wanted is not None else ("element", "port")
        if resolved.record_type not in allowed:
            raise UsageError(
                f"`{field}`: {ref!r} is a {resolved.record_type}, not {' or '.join(allowed)}"
            )
        return resolved.id

    def _entry(self, value: object, key: str, wanted: str) -> object:
        if isinstance(value, dict):
            entry = dict(cast(dict[str, object], value))
            if isinstance(found := entry.get(key), str):
                entry[key] = self.one(found, wanted, key)
            return entry
        return value

    def _template_entry(self, value: object) -> object:
        entry = self._entry(value, "root", "element")
        if isinstance(entry, dict):
            entry = cast(dict[str, object], entry)
            of = entry.get("of")
            if isinstance(of, str):
                if _TEMPLATE_OF.fullmatch(of.strip()) is None:
                    raise UsageError(f"`templates`: {of!r} isn't a template reference")
                resolved = self.session._resolve(self.project, of)  # pyright: ignore[reportPrivateUsage]
                if resolved.context == "model":
                    raise UnknownReference(of, "a record in a template context")
                entry["of"] = f"{resolved.context}:{resolved.id}"
        return entry
