"""Reading a project (api.md §3, §4.3, §4.4): references resolved, the records a reference
covers, one record with its neighbourhood, and records of a type a page at a time.

These are the API's reads: every frontend and every operation slice that reads records
reads them here, and the MCP server's resources (§5) are defined by them. They are
functions of a loaded project; a session loads it (`Session.load`).
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

from pernocta import files
from pernocta.api import names, viewing
from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import GetResult, Json, ListResult, Ref
from pernocta.api.uris import uri
from pernocta.check.invariants import members
from pernocta.code.index import matching_files
from pernocta.code.syntax import Range
from pernocta.model.ids import normalize_id
from pernocta.model.model import Model
from pernocta.model.names import selected_kind
from pernocta.model.records import Connection, Element, Instance, Invariant, Port, View
from pernocta.project import ProjectResult
from pernocta.store.files import emit_record
from pernocta.store.specs import CONNECTION, ELEMENT, INSTANCE, INVARIANT, PORT, VIEW, RecordSpec

RecordType = Literal["element", "port", "connection", "invariant", "instance", "view"]
PREFIXES: dict[str, RecordType] = {
    "E": "element",
    "P": "port",
    "C": "connection",
    "I": "invariant",
    "T": "instance",
    "V": "view",
}
SPECS: dict[str, RecordSpec] = {
    "element": ELEMENT,
    "port": PORT,
    "connection": CONNECTION,
    "invariant": INVARIANT,
    "instance": INSTANCE,
    "view": VIEW,
}
ID = re.compile(r"[EPCIVRTepcivrt]-[0-9A-Za-z]{8}")
_TEMPLATE_REF = re.compile(r"([a-z][a-z0-9]*(?:_[a-z0-9]+)*):([EPCITepcit]-[0-9A-Za-z]{8})")
_PORT_PATH = re.compile(r"([a-z0-9_.]+):([a-z][a-z0-9_]*)")


@dataclass(frozen=True)
class Space:
    """Where a record lives: the model, or one owner's template context."""

    context: str  # "model", or the owner
    model: Model


# ---- references (api.md §3)


def split_revision(ref: str) -> tuple[str, str | None]:
    """`<ref>@<rev>`: the reference, and the git revision it is read at, if any. A
    reference never holds `@`, and a revision may (`HEAD@{1}`), so the first one splits."""
    base, at, rev = ref.strip().partition("@")
    if not at:
        return ref, None
    if not base or not rev:
        raise UsageError(f"{ref!r}: a reference at a revision is `<ref>@<rev>`")
    return base, rev


def resolve(project: ProjectResult, ref: str) -> Ref:
    text = ref.strip()
    if "@" in text:
        raise UsageError(
            f"{ref!r} names a record at a git revision: only reading one record (`show`, "
            "`get`) takes `@<rev>`"
        )
    model = project.project.model
    # `kind:`, `type:` and `domain:` come first: a port of a top-level element named
    # `kind`, `type` or `domain` is referred to by its ID (api.md §3).
    if (named := names.resolve(project, text)) is not None:
        return named
    if (view := viewing.resolve_view(project, text)) is not None:
        return view
    if match := _TEMPLATE_REF.fullmatch(text):
        owner, key = match.group(1), normalize_id(match.group(2))
        context = project.registry.templates.get(owner)
        if context is None:
            raise UnknownReference(ref, f"no template context {owner!r}")
        record_type = PREFIXES[key[0]]
        if key not in table(context.model, record_type):
            raise UnknownReference(ref, f"no {record_type} {key} in {owner}'s templates")
        return reference(context.model, owner, record_type, key)
    if ID.fullmatch(text):
        key = normalize_id(text)
        if key.startswith("R-"):
            if key not in project.project.requirements:
                raise UnknownReference(ref, f"no requirement {key}")
            return Ref(key, "requirement", "model", None)
        record_type = PREFIXES[key[0]]
        if key not in table(model, record_type):
            raise UnknownReference(ref, f"no {record_type} {key} in the model")
        return reference(model, "model", record_type, key)
    if match := _PORT_PATH.fullmatch(text):
        element = _element_by_path(model, match.group(1), ref)
        for port_id in model.ports_of(element):
            if model.ports[port_id].name == match.group(2):
                return reference(model, "model", "port", port_id)
        raise UnknownReference(ref, f"no port {match.group(2)!r} on {match.group(1)}")
    return reference(model, "model", "element", _element_by_path(model, text, ref))


def _element_by_path(model: Model, path: str, ref: str) -> str:
    current: str | None = None
    for name in path.split("."):
        matches = [c for c in model.children(current) if model.elements[c].name == name]
        if not matches:
            where = "at the top level" if current is None else f"in {model.path(current)}"
            raise UnknownReference(ref, f"no element {name!r} {where}")
        if len(matches) > 1:
            raise UsageError(f"{ref!r} is ambiguous: {', '.join(matches)} share a name (S3)")
        current = matches[0]
    assert current is not None
    return current


def reference(model: Model, context: str, record_type: str, key: str) -> Ref:
    if record_type in names.NAME_TYPES:
        return names.ref(record_type, key)
    if record_type == "element":
        path = model.path(key)
    elif record_type == "port":
        path = model.port_path(key)
    else:
        path = None
    return Ref(key, record_type, context, path)


def scope(project: ProjectResult, ref: Ref) -> set[str]:
    """The records a reference covers (cli.md §5.2)."""
    if ref.context == names.REGISTRY:
        return {ref.id}
    model = space_model(project, ref.context)
    if ref.record_type == "element":
        elements = {ref.id, *model.descendants(ref.id)}
        ports = {p for e in elements for p in model.ports_of(e)}
    elif ref.record_type == "port":
        elements, ports = set[str](), {ref.id}
    elif ref.record_type == "instance":
        # An instance covers its images.
        return {ref.id} | {
            record.id
            for records in (model.elements, model.ports, model.connections, model.invariants)
            for record in records.values()
            if any(entry.instance == ref.id for entry in record.templates)
        }
    else:
        return {ref.id}
    covered = elements | ports
    covered |= {
        c.id for c in model.connections.values() if c.from_port in ports or c.to_port in ports
    }
    element_kinds = project.registry.kind_domain("element")
    for invariant in model.invariants.values():
        refs = invariant.from_refs | invariant.to_refs | invariant.within
        named = members(model, refs | invariant.unless_through, element_kinds)
        if set(named) & (elements | ports):
            covered.add(invariant.id)
    return covered


def space_model(project: ProjectResult, context: str) -> Model:
    if context == "model":
        return project.project.model
    return project.registry.templates[context].model


def spaces(project: ProjectResult) -> list[Space]:
    return [
        Space("model", project.project.model),
        *(Space(owner, c.model) for owner, c in sorted(project.registry.templates.items())),
    ]


def get(project: ProjectResult, ref: str, depth: int = 1) -> GetResult:
    if depth < 0:
        raise UsageError("depth is 0 or more")
    resolved = resolve(project, ref)
    if resolved.record_type == "requirement":
        return _get_requirement(project, resolved, depth)
    if resolved.context == names.REGISTRY:
        return names.get(project, resolved, depth)
    model = space_model(project, resolved.context)
    record = lookup(model, resolved.record_type, resolved.id)
    neighbourhood = _neighbourhood(project, model, resolved, record, depth) if depth > 0 else {}
    findings = tuple(f for f in project.findings if f.location.record == resolved.id)
    return GetResult(resolved, record_json(resolved.record_type, record), neighbourhood, findings)


def _get_requirement(project: ProjectResult, ref: Ref, depth: int) -> GetResult:
    """A requirement (api.md §4.3): its front matter, and what it is linked to."""
    requirements = project.project.requirements
    requirement = requirements[ref.id]
    model = project.project.model
    record: Json = {**requirement.front_matter, "file": requirement.file.as_posix()}
    neighbourhood: Json = {}
    if depth > 0:

        def linked(records: Iterable[Element | Invariant], record_type: str) -> list[Json]:
            found: list[Json] = []
            for item in sorted(records, key=lambda r: r.id):
                for satisfied in sorted(item.satisfies):
                    key, _, section = satisfied.partition("#")
                    if key == ref.id:
                        found.append(
                            {
                                "ref": reference(model, "model", record_type, item.id).object(),
                                "section": section or None,
                            }
                        )
            return found

        def requirement_ref(key: str) -> Json:
            return {"id": key, "record_type": "requirement", "context": "model", "path": None}

        neighbourhood = {
            "satisfied_by": linked(model.elements.values(), "element"),
            "invariants": linked(model.invariants.values(), "invariant"),
            "parent": None if requirement.parent is None else requirement_ref(requirement.parent),
            "children": [
                requirement_ref(r.id) for r in requirements.values() if r.parent == ref.id
            ],
            "headings": [
                {"slug": h.slug, "text": h.text, "line": h.line} for h in requirement.headings
            ],
        }
    findings = tuple(f for f in project.findings if f.location.record == ref.id)
    return GetResult(ref, record, neighbourhood, findings)


def _neighbourhood(
    project: ProjectResult,
    model: Model,
    ref: Ref,
    record: Element | Port | Connection | Invariant | Instance | View,
    depth: int,
) -> Json:
    context = ref.context

    def obj(record_type: str, key: str) -> Json:
        return reference(model, context, record_type, key).object()

    found: Json = {}
    match record:
        case Element():
            found["parent"] = None if record.parent is None else obj("element", record.parent)
            found["children"] = _children(model, context, record.id, depth)
            found["ports"] = [_port(model, context, p) for p in model.ports_of(record.id)]
            found["requirements"] = [
                {"ref": r, "uri": uri("requirement", r.split("#")[0])}
                for r in sorted(record.satisfies)
            ]
            found["code"] = [code_locations(project, b) for b in sorted(record.binds)]
        case Port():
            found["element"] = obj("element", record.element)
            found["connections"] = _port(model, context, record.id)["connections"]
            if record.direction == "produces":
                found["affected_by"] = {
                    kind: {
                        "definite": sorted(relation.definite),
                        "possible": sorted(relation.possible),
                    }
                    for kind in sorted(record.affected_by)
                    if (relation := model.affects_bounds(record.element, kind).get(record.id))
                }
        case Connection():
            found["from"] = obj("port", record.from_port)
            found["to"] = obj("port", record.to_port)
        case Invariant():
            for name, refs in (
                ("from", record.from_refs),
                ("to", record.to_refs),
                ("within", record.within),
                ("unless_through", record.unless_through),
            ):
                found[name] = [
                    {"kind": kind}
                    if (kind := selected_kind(r))
                    else obj("element" if r.startswith("E-") else "port", r)
                    for r in sorted(refs)
                ]
        case View():
            found["elements"] = [obj("element", e) for e in sorted(record.elements)]
        case Instance():
            found["template"] = record.template
            found["images"] = _images(project, ref)
    if not isinstance(record, View | Instance):
        found["templates"] = [
            {
                "of": template_reference(project, entry.of),
                "instance": obj("instance", entry.instance),
            }
            for entry in sorted(record.templates, key=lambda e: (e.of, e.instance))
        ]
        found["images"] = _images(project, ref)
    if isinstance(record, Element | Port):
        element_kinds = project.registry.kind_domain("element")
        found["invariants"] = [
            obj("invariant", i.id)
            for i in sorted(model.invariants.values(), key=lambda i: i.id)
            if record.id
            in members(model, i.from_refs | i.to_refs | i.within | i.unless_through, element_kinds)
        ]
    return found


def _children(model: Model, context: str, element: str, depth: int) -> list[Json]:
    children: list[Json] = []
    for child in model.children(element):
        entry = reference(model, context, "element", child).object()
        if depth > 1:
            entry["children"] = _children(model, context, child, depth - 1)
        children.append(entry)
    return children


def _port(model: Model, context: str, port_id: str) -> Json:
    port = model.ports[port_id]
    connections: list[Json] = []
    for connection_id in model.connections_of(port_id):
        connection = model.connections[connection_id]
        peer = connection.to_port if connection.from_port == port_id else connection.from_port
        connections.append(
            {
                "ref": reference(model, context, "connection", connection_id).object(),
                "peer": reference(model, context, "port", peer).object()
                if peer in model.ports
                else {"id": peer, "record_type": "port", "context": context, "path": None},
            }
        )
    return {
        "ref": reference(model, context, "port", port_id).object(),
        "direction": port.direction,
        "connections": connections,
    }


def template_reference(project: ProjectResult, of: str) -> Json:
    """A template record that a record follows (`<owner>:<ID>`), as a reference object."""
    owner, _, key = of.partition(":")
    context = project.registry.templates.get(owner)
    record_type = PREFIXES[key[0]]
    if context is None or key not in table(context.model, record_type):
        return {"id": key, "record_type": record_type, "context": owner, "path": None}
    return reference(context.model, owner, record_type, key).object()


def _images(project: ProjectResult, ref: Ref) -> list[Json]:
    """What follows this record: for a template record, its images; for an instance,
    every image in it."""
    of = f"{ref.context}:{ref.id}"
    images: list[Json] = []
    for space in spaces(project):
        for record_type in ("element", "port", "connection", "invariant"):
            for key, record in sorted(table(space.model, record_type).items()):
                for entry in sorted(record.templates, key=lambda e: (e.of, e.instance)):
                    follows = ref.context != "model" and entry.of == of
                    inside = (
                        ref.record_type == "instance"
                        and space.context == ref.context
                        and entry.instance == ref.id
                    )
                    if follows or inside:
                        images.append(
                            {
                                "ref": reference(
                                    space.model, space.context, record_type, key
                                ).object(),
                                "of": entry.of,
                                "instance": entry.instance,
                            }
                        )
    return images


def code_locations(project: ProjectResult, binding: str) -> Json:
    """Where a binding's code is (api.md §4.3): `path:` globs resolve to files, symbols
    to the definitions their pack finds, each with its range and its name's range. At a git
    revision a file has no URI: what is on disk isn't what the commit holds."""
    scheme, _, value = binding.partition(":")
    root = project.project.config.root

    def file_uri(file: str) -> str | None:
        return None if files.committed(root) else (root / file).resolve().as_uri()

    locations: list[Json] = []
    answer: str | None = None
    if scheme == "path":
        matched = matching_files(root, value)
        answer = "yes" if matched else "no"
        for file in matched:
            locations.append(
                {
                    "file": file,
                    "uri": file_uri(file),
                    "range": None,
                    "name_range": None,
                }
            )
    elif project.code is not None and (resolution := project.code.resolve(binding)):
        answer = resolution.answer.value
        for d in resolution.definitions:
            locations.append(
                {
                    "file": d.file,
                    "uri": file_uri(d.file),
                    "range": _range_json(d.range),
                    "name_range": _range_json(d.name_range),
                    "kind": d.kind,
                }
            )
    return {"binding": binding, "resolves": answer, "locations": locations}


def list_records(
    project: ProjectResult,
    record_type: str,
    context: str = "model",
    cursor: str | None = None,
    limit: int = 100,
    query: str | None = None,
) -> ListResult:
    """Records of one type, a page at a time, sorted by key. `query` keeps those whose ID,
    name, path, title or description contains it, ignoring case (api.md §4.4)."""
    if query is None or not query.strip():
        return _list(project, record_type, context, cursor, limit)
    if limit < 1:
        raise UsageError("limit is 1 or more")
    wanted = query.strip().casefold()
    everything = _list(project, record_type, context, None, sys.maxsize).items
    matched = [
        item
        for item in everything
        if any(
            isinstance(item.get(key), str) and wanted in item[key].casefold()
            for key in ("id", "name", "path", "title", "description")
        )
    ]
    page = [i for i in matched if i["id"] >= (cursor or "")][: limit + 1]
    return ListResult(tuple(page[:limit]), page[limit]["id"] if len(page) > limit else None)


def _list(
    project: ProjectResult, record_type: str, context: str, cursor: str | None, limit: int
) -> ListResult:
    if record_type not in (*SPECS, "requirement", *names.NAME_TYPES):
        known = ", ".join((*SPECS, "requirement", *names.NAME_TYPES))
        raise UsageError(f"no record type {record_type!r}: one of {known}")
    if limit < 1:
        raise UsageError("limit is 1 or more")
    if record_type in names.NAME_TYPES:
        # Names belong to the registry: the project's, its packs' and the core's.
        return names.list_names(project, record_type, cursor, limit)
    if record_type == "requirement":
        # Requirements belong to the project, not to template contexts.
        requirements = project.project.requirements
        found = sorted(requirements) if context == "model" else []
        page = [k for k in found if k >= (cursor or "")][: limit + 1]
        listed: list[Json] = [
            {
                "id": key,
                "record_type": "requirement",
                "context": "model",
                "path": None,
                "title": requirements[key].title,
            }
            for key in page[:limit]
        ]
        return ListResult(tuple(listed), page[limit] if len(page) > limit else None)
    if context != "model" and context not in project.registry.templates:
        raise UnknownReference(context, f"no template context {context!r}")
    model = space_model(project, context)
    if record_type == "view" and context != "model":
        keys: list[str] = []
    else:
        keys = sorted(table(model, record_type))
    start = cursor or ""
    page = [k for k in keys if k >= start][: limit + 1]
    items: list[Json] = []
    for key in page[:limit]:
        item = reference(model, context, record_type, key).object()
        record = lookup(model, record_type, key)
        for field in ("name", "description"):
            if (value := getattr(record, field, None)) is not None:
                item[field] = value
        items.append(item)
    return ListResult(tuple(items), page[limit] if len(page) > limit else None)


def _range_json(span: Range) -> Json:
    return {
        "start": {"line": span.start.line, "column": span.start.column},
        "end": {"line": span.end.line, "column": span.end.column},
    }


def table(model: Model, record_type: str) -> dict[str, Any]:
    return {
        "element": dict(model.elements),
        "port": dict(model.ports),
        "connection": dict(model.connections),
        "invariant": dict(model.invariants),
        "instance": dict(model.instances),
        "view": dict(model.views),
    }[record_type]


def lookup(model: Model, record_type: str, key: str) -> Any:
    return table(model, record_type)[key]


def record_json(record_type: str, record: object) -> Json:
    """A record's table as its file holds it (api.md §4.3), read as JSON."""
    spec = SPECS[record_type]
    table: Json = tomllib.loads(emit_record(spec, record))[spec.type][0]
    return table
