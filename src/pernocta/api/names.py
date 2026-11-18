"""Kinds, types and domains in the API (api.md §3, §4.3, §4.4, §5; phase 3, 3d).

They are registry names, not records with IDs: `kind:c4.component`, `type:custom.event`,
`domain:python`. They come from the project, its packs, or the core's vocabulary, and are
read-only except for the project's own kinds and types (`api/writes.py`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import GetResult, Json, ListResult, Ref, ResourceResult, location_json
from pernocta.api.uris import uri
from pernocta.model.ids import is_id
from pernocta.project import ProjectResult
from pernocta.registry.registry import Origin, Use
from pernocta.store.files import emit_record
from pernocta.store.specs import DOMAIN, KIND, TYPE, RecordSpec
from pernocta.vocabulary import (
    ANY_TYPE,
    CONNECTION_KINDS,
    NOTHING_TYPE,
    PROJECT,
    UNIT,
)

REGISTRY = "registry"  # the context of every registry name's reference object
NAME_TYPES = ("kind", "type", "domain")
NAME_REF = re.compile(r"(kind|type|domain):([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)")
SPECS: dict[str, RecordSpec] = {"kind": KIND, "type": TYPE, "domain": DOMAIN}
# The core's own names: kinds every project has, and the top and bottom of types.
CORE: dict[str, dict[str, str]] = {
    "kind": {
        UNIT: "Every element is a unit, whatever its kinds say",
        **{kind: "A connection kind of the core" for kind in CONNECTION_KINDS},
    },
    "type": {ANY_TYPE: "Every value", NOTHING_TYPE: "No value"},
}
_PREFIX_TYPES = {"E": "element", "P": "port", "C": "connection", "I": "invariant", "V": "view"}
_DEFINITION_FILES = {"kinds": "kind", "types": "type", "domains": "domain"}


def ref(record_type: str, name: str) -> Ref:
    return Ref(name, record_type, REGISTRY, None)


def resolve(project: ProjectResult, text: str) -> Ref | None:
    """The name a `kind:`, `type:` or `domain:` reference names; None if `text` isn't one."""
    match = NAME_REF.fullmatch(text)
    if match is None:
        return None
    record_type, name = match.group(1), match.group(2)
    if name not in _table(project, record_type) and name not in CORE.get(record_type, {}):
        raise UnknownReference(text, f"no {record_type} {name}")
    return ref(record_type, name)


def get(project: ProjectResult, target: Ref, depth: int) -> GetResult:
    registry = project.registry
    name, record_type = target.id, target.record_type
    entry = _table(project, record_type).get(name)
    if entry is None:
        record: Json = {"name": name, "description": CORE[record_type][name]}
        origin: Json = {"owner": None, "version": None, "file": None, "line": None}
    else:
        record = _record(record_type, entry.record)
        origin = _origin(entry.origin)
    neighbourhood: Json = {}
    if depth > 0:
        neighbourhood = {"origin": origin}
        if record_type == "kind":
            neighbourhood |= _kind(project, name)
        elif record_type == "type":
            neighbourhood |= _type(project, name)
        else:
            neighbourhood |= _domain(project, name)
        neighbourhood["uses"] = [_use(project, use) for use in registry.uses.get(name, ())]
    findings = tuple(f for f in project.findings if f.location.record == name)
    return GetResult(target, record, neighbourhood, findings)


def list_names(
    project: ProjectResult, record_type: str, cursor: str | None, limit: int
) -> ListResult:
    table = _table(project, record_type)
    names = sorted({*table, *CORE.get(record_type, {})})
    page = [n for n in names if n >= (cursor or "")][: limit + 1]
    items: list[Json] = []
    for name in page[:limit]:
        entry = table.get(name)
        item = ref(record_type, name).object()
        item["owner"] = entry.origin.owner if entry is not None else None
        description = (
            getattr(entry.record, "description", None) if entry else CORE[record_type][name]
        )
        if description is not None:
            item["description"] = description
        items.append(item)
    return ListResult(tuple(items), page[limit] if len(page) > limit else None)


def icon(project: ProjectResult, uri: str, name: str) -> ResourceResult:
    """A kind's icon, its own or the one its ancestors agree on, if K1 found it usable."""
    registry = project.registry
    if name not in registry.kinds:
        raise UnknownReference(uri, f"no kind {name}")
    found = registry.icon(name)
    if found is None:
        raise UnknownReference(uri, f"kind {name} has no icon, nor one its ancestors agree on")
    text = icon_text(project, name)
    if text is None:
        raise UnknownReference(uri, f"kind {found[0]}'s icon isn't usable (K1)")
    return ResourceResult(uri, "image/svg+xml", text)


def icon_text(project: ProjectResult, name: str) -> str | None:
    """A kind's icon as SVG text: its own or the one its ancestors agree on, if K1 found it
    usable."""
    registry = project.registry
    found = registry.icon(name) if name in registry.kinds else None
    if found is None:
        return None
    owner_kind, path = found
    if any(f.code in ("K1", "D7") and f.location.record == owner_kind for f in project.findings):
        return None
    owner = registry.kinds[owner_kind].origin.owner or PROJECT
    return (registry.root_of(owner) / path).read_bytes().decode("utf-8")


# ---- neighbourhoods


def _kind(project: ProjectResult, name: str) -> Json:
    registry = project.registry
    entry = registry.kinds.get(name)
    kinds = registry.kinds
    found = registry.icon(name) if entry is not None else None
    sorts = (
        sorted(entry.record.sorts) if entry else (["element"] if name == UNIT else ["connection"])
    )
    ancestors = registry.kind_ancestors(name) - {name}
    if "element" in sorts and name != UNIT:
        ancestors |= {UNIT}  # every element kind is a unit (ADR 0015 §1)
    return {
        "sorts": sorts,
        "refines": _refs("kind", entry.record.refines if entry else ()),
        "refined_by": _refs("kind", (k for k, e in kinds.items() if name in e.record.refines)),
        "includes": _refs("kind", entry.record.includes if entry else ()),
        "included_by": _refs("kind", (k for k, e in kinds.items() if name in e.record.includes)),
        "ancestors": _refs("kind", ancestors),
        "attrs": {
            key: {"type": attr.type, "default": attr.default, "declared_by": list(attr.declared_by)}
            for key, attr in registry.attributes(name).items()
        },
        "icon": None
        if found is None
        else {"uri": uri("icon", name), "from": ref("kind", found[0]).object()},
    }


def _type(project: ProjectResult, name: str) -> Json:
    types = project.registry.types
    entry = types.get(name)
    return {
        "refines": _refs("type", entry.record.refines if entry else ()),
        "refined_by": _refs("type", (t for t, e in types.items() if name in e.record.refines)),
        "definition": entry.record.definition if entry else None,
    }


def _domain(project: ProjectResult, name: str) -> Json:
    entry = project.registry.domains[name]
    code = project.code
    binding = code is not None and name in code.schemes and name not in code.unusable
    values = project.registry.domain(name) is not None  # sets, versions and type sources
    implemented = [
        c for c in sorted(entry.record.capabilities) if (binding if c == "binding" else values)
    ]
    return {
        "capabilities": sorted(entry.record.capabilities),
        "implemented": implemented,
        "grammars": sorted(entry.record.grammars),
        "unusable": None if code is None else code.unusable.get(name),
    }


def _refs(record_type: str, names: Iterable[str]) -> list[Json]:
    return [ref(record_type, n).object() for n in sorted(set(names))]


def _use(project: ProjectResult, use: Use) -> Json:
    """A use, with a reference to what uses it where one can be given."""
    where = use.location
    used_by: Json | None = None
    if where.record is not None and is_id(where.record):
        record_type = _PREFIX_TYPES[where.record[0]]
        parts = where.file.parts if where.file is not None else ()
        if parts[:1] == ("templates",):
            context = PROJECT
        elif "templates" in parts and use.owner not in (None, PROJECT):
            context = use.owner
        else:
            context = "model"
        used_by = Ref(where.record, record_type, context, None).object()
    elif where.record is not None and where.file is not None:
        record_type = _DEFINITION_FILES.get(where.file.stem)
        if record_type is not None:
            used_by = ref(record_type, where.record).object()
    return {"by": used_by, "owner": use.owner, "location": location_json(where)}


# ---- records


def _table(project: ProjectResult, record_type: str) -> dict[str, Any]:
    registry = project.registry
    if record_type == "kind":
        return dict(registry.kinds)
    if record_type == "type":
        return dict(registry.types)
    if record_type == "domain":
        return dict(registry.domains)
    raise UsageError(f"no registry name type {record_type!r}: one of {', '.join(NAME_TYPES)}")


def entry(project: ProjectResult, record_type: str, name: str) -> Any:
    """The registry entry for a name, or None for the core's own names."""
    return _table(project, record_type).get(name)


def record_json(record_type: str, record: object) -> Json:
    """A kind's, type's or domain's table as its file holds it, read as JSON."""
    return _record(record_type, record)


def _record(record_type: str, record: object) -> Json:
    import tomllib

    spec = SPECS[record_type]
    table: Json = tomllib.loads(emit_record(spec, record))[spec.type][0]
    return table


def _origin(origin: Origin) -> Json:
    where = origin.location
    return {
        "owner": origin.owner,
        "version": origin.version,
        "file": None if where.file is None else where.file.as_posix(),
        "line": where.line,
    }
