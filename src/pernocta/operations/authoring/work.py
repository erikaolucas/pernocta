"""Writing records (api.md §4.9): `create`, `update`, `remove` and `use_template`.

Each loads the project, resolves the references it is given, and makes the change with
`pernocta.authoring`; the core's write transaction (`pernocta.api.writes`) checks the
changed project in memory, and only then hands the files to the store, which refuses if
any changed meanwhile (api.md §7).
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any, cast

from pernocta import authoring
from pernocta.api import names, reading, writes
from pernocta.api.errors import InvalidChange, UnknownReference, UsageError
from pernocta.api.results import Ref, WriteResult
from pernocta.authoring import instances
from pernocta.model.ids import new_id
from pernocta.model.model import Model
from pernocta.model.names import is_snake_name, owner_of, selected_kind
from pernocta.model.records import LIFECYCLE, View
from pernocta.problems import Location, Problem
from pernocta.project import ProjectResult
from pernocta.store.specs import KIND, TEMPLATE_SPECS, TYPE, RecordSpec
from pernocta.views import drawn, primary_view
from pernocta.vocabulary import PROJECT, UNMODELLED

if TYPE_CHECKING:
    from pernocta.api.session import Actor, Session

ROOT = "root"  # the project's top view (ADR 0021 §1)
type Json = dict[str, Any]

# Fields that refer to other records, and what they must refer to (None: element or port).
_REFERENCES: dict[str, dict[str, str | None]] = {
    "element": {"parent": "element"},
    "port": {"element": "element"},
    "connection": {"from": "port", "to": "port"},
    "invariant": {"from": None, "to": None, "within": None, "unless_through": None},
    "view": {
        "of": "element",
        "elements": "element",
        "expanded": "element",
        "hidden": "element",
    },
}
_PREFIX = {
    "element": "E",
    "port": "P",
    "connection": "C",
    "invariant": "I",
    "instance": "T",
    "view": "V",
}
_CONTEXTS = ("model", PROJECT)


def split_context(context: str) -> tuple[str, str | None]:
    """`model`, `custom`, or `custom:<template>`: a context, and the template written to."""
    base, _, template = context.partition(":")
    return base, template or None


# ---- the operations (api.md §4.9)


def create(
    session: Session,
    record_type: str,
    fields: Mapping[str, object],
    context: str = "model",
    actor: Actor | None = None,
    view: str | None = None,
) -> WriteResult:
    """Add a record; pernocta assigns its ID. An element is added to `view`, or else to
    its parent's primary view, if the view wouldn't draw it anyway (ADR 0021 §5)."""
    del actor  # for the change journal (api.md §7)
    return _create(session, record_type, fields, context, view)


def update(
    session: Session,
    ref: str,
    set: Mapping[str, object] | None = None,
    unset: Iterable[str] = (),
    actor: Actor | None = None,
) -> WriteResult:
    """Replace some of a record's fields, and remove others."""
    del actor  # for the change journal (api.md §7)
    return _update(session, ref, set or {}, unset)


def remove(session: Session, ref: str, actor: Actor | None = None) -> WriteResult:
    """Remove a record, with the ports and connections that can't exist without it."""
    del actor  # for the change journal (api.md §7)
    return _remove(session, ref)


def use_template(
    session: Session,
    template: str,
    parent: str | None = None,
    assign: Mapping[str, str] | None = None,
    copy: bool = False,
    context: str = "model",
    actor: Actor | None = None,
    lifecycle_status: str | None = None,
) -> WriteResult:
    """Write an instance of the template `<owner>:<name>`: an instance record, and an
    image of each of its records, around existing records where `assign` names them.
    The elements it creates get `lifecycle_status`, if given."""
    del actor  # for the change journal (api.md §7)
    return _use_template(session, template, parent, assign or {}, copy, context, lifecycle_status)


def _create(
    session: Session,
    record_type: str,
    fields: Mapping[str, object],
    context: str,
    view: str | None = None,
) -> WriteResult:
    context, into = split_context(context)
    spec = _spec(record_type, context, into)
    if "id" in fields:
        raise UsageError("a new record's `id` is assigned by pernocta: leave it out")
    project = session.load()
    model, templates = project.project.model, project.project.templates
    resolver = _Resolver(project, context)
    table = resolver.fields(record_type, fields)
    if record_type in authoring.NAMED:
        name = table.get("name")
        if not isinstance(name, str):
            raise UsageError(f"a new {record_type} needs a `name`")
        if owner_of(name) != PROJECT:
            raise UsageError(
                f"the project's own {record_type}s are named `{PROJECT}.…`; "
                f"{name!r} would be {owner_of(name)}'s"
            )
        if name in getattr(model, authoring.STEMS[record_type]):
            raise UsageError(f"the project has a {record_type} {name} already")
        record = _build(spec, table)
        space = authoring.put(model, record_type, record)
        return writes.commit(session, project, context, space, created=[(record_type, name)])
    taken = _ids(model) | _ids(templates)
    key = new_id(_PREFIX[record_type], taken)  # pyright: ignore[reportArgumentType]
    record = _build(spec, {"id": key, **table})
    space = authoring.put(resolver.space, record_type, record)
    if context != "model":
        space = _placed_in_template(space, record_type, record, into)
    if record_type != "element" or context != "model":
        if view is not None:
            raise UsageError("only elements of the model are added to views")
        return writes.commit(session, project, context, space, created=[(record_type, key)])
    # Added to a view in the same write, whoever creates it (ADR 0021 §5).
    space, placed_in = placed(project, space, key, view)
    updated = [("view", placed_in)] if placed_in is not None else []
    return writes.commit(
        session, project, context, space, created=[(record_type, key)], updated=updated
    )


def _placed_in_template(space: Model, record_type: str, record: Any, into: str | None) -> Model:
    """A new record of the project's templates, in its template (ADR 0026 §2): a top-level
    element or an instance in the one the context names, anything else in its top-level
    element's."""
    if record_type == "instance" or (record_type == "element" and record.parent is None):
        if into is None:
            raise UsageError(
                f"a new top-level element or instance of the project's templates goes in a "
                f"template: give the context as `{PROJECT}:<template>`"
            )
        return authoring.in_template(space, record.id, into)
    found = space.template_name(record)
    if into is not None and found != into:
        raise UsageError(f"this {record_type} belongs to template {found}, not {into}")
    return space


def _update(
    session: Session, ref: str, set_fields: Mapping[str, object], unset: Iterable[str]
) -> WriteResult:
    project = session.load()
    target = reading.resolve(project, ref)
    _own(project, target)
    context = "model" if target.record_type in authoring.NAMED else target.context
    spec = _spec(target.record_type, context)
    unset = list(unset)
    for name in [*set_fields, *unset]:
        if name == "id":
            raise UsageError("a record's `id` never changes")
        if name == "name" and target.record_type in authoring.NAMED:
            raise UsageError(
                f"a {target.record_type}'s name never changes, since records refer to it: "
                "create one under the new name instead"
            )
    known = {f.key for f in spec.fields} | {d.key for d in spec.dotted}
    for name in unset:
        if name not in known:
            raise UsageError(f"{target.record_type} records have no field {name!r}")
        if name in set_fields:
            raise UsageError(f"{name!r} is both set and unset")
    resolver = _Resolver(project, context)
    if target.record_type in authoring.NAMED:
        table = names.record_json(target.record_type, _record(resolver.space, target))
    else:
        table = reading.record_json(target.record_type, _record(resolver.space, target))
    for name in unset:
        table.pop(name, None)
    table.update(resolver.fields(target.record_type, set_fields))
    record = _build(spec, table)
    space = authoring.put(resolver.space, target.record_type, record)
    return writes.commit(
        session, project, context, space, updated=[(target.record_type, target.id)]
    )


def _remove(session: Session, ref: str) -> WriteResult:
    project = session.load()
    target = reading.resolve(project, ref)
    if target.record_type in authoring.NAMED:
        return _remove_name(session, project, target)
    _spec(target.record_type, target.context)
    resolver = _Resolver(project, target.context)
    space = resolver.space
    going = authoring.owned(space, target.record_type, target.id)
    ids = {key for _, key in going}
    # In the project's templates, records also follow a template through `of`: in the
    # model, and in other templates (meta-templates, ADR 0017).
    owner = PROJECT if target.context == PROJECT else None
    # Views only show elements: they let go of a removed one rather than hold it.
    holding = [
        (target.context, r)
        for r in authoring.referrers(space, ids, owner)
        if r.key not in ids and r.record_type != "view"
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
    removed = [writes.reference(project, target.context, t, k) for t, k in going]
    changed = authoring.drop(space, going)
    changed, views = authoring.out_of_views(changed, ids)
    updated = [("view", v) for v in views]
    return writes.commit(
        session, project, target.context, changed, updated=updated, removed=removed
    )


def _use_template(
    session: Session,
    template: str,
    parent: str | None,
    assign: Mapping[str, str],
    copy: bool,
    context: str,
    lifecycle_status: str | None = None,
) -> WriteResult:
    context, into = split_context(context)
    _spec("element", context, into)
    if lifecycle_status is not None and lifecycle_status not in LIFECYCLE:
        raise UsageError(f"`lifecycle_status` is one of {', '.join(LIFECYCLE)}")
    if context != "model" and into is None:
        raise UsageError(f"an instance in the project's templates goes in one: `{PROJECT}:<name>`")
    project = session.load()
    owner, name = _template_name(project, template)
    template_model = project.registry.templates[owner].model
    resolver = _Resolver(project, context)
    assigned: dict[str, str] = {}
    for key, value in assign.items():
        template_key = _template_part(project, template_model, owner, name, key)
        part = _record_type(template_key)
        assigned[template_key] = resolver.one(value, part, "assign")
    parent_id = None if parent is None else resolver.one(parent, "element", "parent")
    taken = _ids(project.project.model) | _ids(project.project.templates)

    def fresh(prefix: str) -> str:
        key = new_id(prefix, taken)  # pyright: ignore[reportArgumentType]
        taken.add(key)
        return key

    try:
        written = instances.instantiate(
            resolver.space,
            template_model,
            owner,
            name,
            parent_id,
            assigned,
            copy,
            fresh,
            into,
            lifecycle_status,
        )
    except instances.InstanceError as error:
        raise UsageError(str(error)) from error
    # The new records' fields are checked as any created record's are.
    for record_type, key in written.created:
        record = _record(written.model, Ref(key, record_type, context, None))
        _build(_spec(record_type, context), reading.record_json(record_type, record))
    return writes.commit(
        session,
        project,
        context,
        written.model,
        created=written.created,
        updated=written.updated,
    )


def _template_name(project: ProjectResult, text: str) -> tuple[str, str]:
    """A template, `<owner>:<name>` (ADR 0026 §2)."""
    owner, separator, name = text.strip().partition(":")
    context = project.registry.templates.get(owner) if separator else None
    if context is None:
        raise UnknownReference(text, "a template `<owner>:<name>`, from the project or a pack")
    if name not in context.model.templates():
        known = ", ".join(context.model.templates()) or "none"
        raise UnknownReference(text, f"one of {owner}'s templates: {known}")
    return owner, name


def _record_type(key: str) -> str:
    return {"E": "element", "P": "port", "C": "connection"}.get(key[0], "element")


def _template_part(project: ProjectResult, template: Model, owner: str, name: str, key: str) -> str:
    """A template record named by a template reference, a bare ID, or a path within the
    template: `caller`, `caller.part`, `caller:out` for a port."""
    text = key.strip()
    if ":" in text and _TEMPLATE_OF.fullmatch(text) and text.split(":")[0] == owner:
        found = reading.resolve(project, text).id
    elif re.fullmatch(r"[EPCepc]-[0-9A-Za-z]{8}", text):
        found = reading.resolve(project, f"{owner}:{text}").id
    else:
        path, _, port_name = text.partition(":")
        current: str | None = None
        for step in path.split("."):
            matches = [
                c
                for c in template.children(current)
                if template.elements[c].name == step
                and template.template_name(template.elements[c]) == name
            ]
            if len(matches) != 1:
                raise UnknownReference(key, f"one element {step!r} in the template {owner}:{name}")
            current = matches[0]
        assert current is not None
        if not port_name:
            return current
        for port_id in template.ports_of(current):
            if template.ports[port_id].name == port_name:
                return port_id
        raise UnknownReference(key, f"a port {port_name!r} in the template {owner}:{name}")
    return found


def _own(project: ProjectResult, target: Ref) -> None:
    """Only the project's own kinds and types are written: never a pack's or the core's."""
    if target.context != names.REGISTRY:
        return
    if target.record_type not in authoring.NAMED:
        raise UsageError("domains are declared by packs, which pernocta never writes")
    if target.id not in getattr(project.project.model, authoring.STEMS[target.record_type]):
        entry = names.entry(project, target.record_type, target.id)
        owner = "the core's" if entry is None else f"pack {entry.origin.owner}'s"
        raise UsageError(
            f"{target.record_type} {target.id} is {owner}: pernocta writes only the "
            "project's own kinds and types"
        )


def _remove_name(session: Session, project: ProjectResult, target: Ref) -> WriteResult:
    """A kind or type is removed only once nothing uses it, so no name dangles (D7)."""
    _own(project, target)
    uses = [u for u in project.registry.uses.get(target.id, ()) if u.location.record != target.id]
    if uses:
        problems = [Problem(u.location, f"uses {target.record_type} {target.id}") for u in uses]
        count = len(problems)
        raise InvalidChange(
            f"{target.record_type} {target.id} can't be removed: it is used {count} "
            f"time{'s' * (count != 1)}",
            problems,
        )
    space = authoring.drop(project.project.model, [(target.record_type, target.id)])
    return writes.commit(session, project, "model", space, removed=[target])


# ---- helpers


def _spec(record_type: str, context: str, into: str | None = None) -> RecordSpec:
    if record_type in authoring.NAMED:
        if context != "model":
            raise UsageError(f"{record_type}s belong to the model, not a template context")
        return KIND if record_type == "kind" else TYPE
    if record_type not in reading.SPECS:
        known = ", ".join((*reading.SPECS, *sorted(authoring.NAMED)))
        raise UsageError(f"no record type {record_type!r}: one of {known}")
    if context not in _CONTEXTS:
        raise UsageError(
            f"records are written to the model or the project's templates ({PROJECT}), "
            f"not {context!r}: pernocta never writes pack files"
        )
    if into is not None and context != PROJECT:
        raise UsageError(f"only the project's templates have templates: {context}:{into}")
    if into is not None and not is_snake_name(into):
        raise UsageError(f"a template's name is snake_case, not {into!r}")
    if context == PROJECT:
        spec = next((s for s in TEMPLATE_SPECS if s.type == record_type), None)
        if spec is None:
            raise UsageError(f"{record_type}s belong to the model, not a template context")
        return spec
    return reading.SPECS[record_type]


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
        *model.instances,
        *model.views,
    }


def _record(model: Model, ref: Ref) -> Any:
    return cast(Mapping[str, Any], getattr(model, authoring.STEMS[ref.record_type]))[ref.id]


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

    def __init__(self, project: ProjectResult, context: str) -> None:
        self.project = project
        self.context = context
        self.space = project.project.model if context == "model" else project.project.templates

    def fields(self, record_type: str, fields: Mapping[str, object]) -> Json:
        table: Json = dict(fields)
        for name, wanted in _REFERENCES.get(record_type, {}).items():
            value = table.get(name)
            if isinstance(value, str):
                table[name] = self.one(value, wanted, name)
            elif isinstance(value, list):
                table[name] = [
                    self.one(v, wanted, name) if isinstance(v, str) else v
                    for v in cast(list[object], value)
                ]
        affected_by = table.get("affected_by") if record_type == "port" else None
        if isinstance(affected_by, dict):
            table["affected_by"] = {
                kind: [
                    self.one(v, "port", "affected_by")
                    if isinstance(v, str) and v.strip() != UNMODELLED
                    else v
                    for v in cast(list[object], inputs)
                ]
                if isinstance(inputs, list)
                else inputs
                for kind, inputs in cast(dict[str, object], affected_by).items()
            }
        entries = table.get("templates")
        if isinstance(entries, list):
            table["templates"] = [self._template_entry(e) for e in cast(list[object], entries)]
        return table

    def one(self, ref: str, wanted: str | None, field: str) -> str:
        """One reference, as an ID of this context."""
        project = self.project
        text = ref.strip()
        if wanted is None and selected_kind(text) is not None:
            return text  # every element of a kind (ADR 0034 §3); the registry checks it
        if self.context != "model" and not text.startswith(f"{self.context}:"):
            text = f"{self.context}:{text}"
        resolved = reading.resolve(project, text)
        if resolved.context != self.context:
            where = "the model" if self.context == "model" else f"{self.context}'s templates"
            raise UsageError(f"`{field}`: {ref!r} isn't in {where}")
        allowed = (wanted,) if wanted is not None else ("element", "port")
        if (found := resolved.record_type) not in allowed:
            a = "an" if found[0] in "aeiou" else "a"
            raise UsageError(f"`{field}`: {ref!r} is {a} {found}, not {' or '.join(allowed)}")
        return resolved.id

    def _entry(self, value: object, key: str, wanted: str) -> object:
        if isinstance(value, dict):
            entry = dict(cast(dict[str, object], value))
            if isinstance(found := entry.get(key), str):
                entry[key] = self.one(found, wanted, key)
            return entry
        return value

    def _template_entry(self, value: object) -> object:
        entry = self._entry(value, "instance", "instance")
        if isinstance(entry, dict):
            entry = cast(dict[str, object], entry)
            of = entry.get("of")
            if isinstance(of, str):
                if _TEMPLATE_OF.fullmatch(of.strip()) is None:
                    raise UsageError(f"`templates`: {of!r} isn't a template reference")
                resolved = reading.resolve(self.project, of)
                if resolved.context == "model":
                    raise UnknownReference(of, "a record in a template context")
                entry["of"] = f"{resolved.context}:{resolved.id}"
        return entry


# ---- views (ADR 0021 §5)


def placed(
    project: ProjectResult, model: Model, element: str, view_ref: str | None
) -> tuple[Model, str | None]:
    """The model with a new element added to a view: the one given, or its parent's
    primary view, or the root view for a top-level element. The view lists the element
    only if it wouldn't draw it anyway. Returns the view's ID if the view changed."""
    if view_ref is not None:
        view: View | None = _view(project, view_ref)
    else:
        parent = model.elements[element].parent
        if parent is not None:
            view = primary_view(model, parent)
        else:
            view = next((v for v in model.views.values() if v.name == ROOT), None)
    if view is None:
        return model, None
    view = model.views[view.id]
    if element in drawn(model, view):
        return model, None
    view = dataclasses.replace(view, elements=view.elements | {element})
    return authoring.put(model, "view", view), view.id


def _view(project: ProjectResult, ref: str) -> View:
    target = reading.resolve(project, ref)
    if target.record_type != "view" or target.context != "model":
        raise UsageError(f"{ref!r} isn't a view")
    return project.project.model.views[target.id]
