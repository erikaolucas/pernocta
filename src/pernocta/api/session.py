"""Sessions (api.md §2): one project, and the operations on it."""

from __future__ import annotations

import contextlib
import functools
import json
import re
import sys
import threading
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import watchfiles

from pernocta import files
from pernocta.api import context as change_context
from pernocta.api import names, revisions, viewing, writes
from pernocta.api.errors import (
    AlreadyExists,
    FetchFailed,
    ProjectLoadError,
    ProjectNotFound,
    StaleWrite,
    UnknownReference,
    UsageError,
)
from pernocta.api.results import (
    ChangesResult,
    CheckResult,
    ContextResult,
    ExportResult,
    FetchResult,
    FormatResult,
    GetResult,
    InitResult,
    Json,
    ListResult,
    LockResult,
    NewRequirementResult,
    PacksResult,
    PackStatus,
    Ref,
    ResourceResult,
    RevisionResult,
    WriteResult,
)
from pernocta.check.invariants import members
from pernocta.check.stats import stats as model_stats
from pernocta.code import grammars
from pernocta.code.index import matching_files
from pernocta.code.syntax import Range
from pernocta.export import likec4
from pernocta.model.ids import new_id, normalize_id
from pernocta.model.model import Model
from pernocta.model.names import is_snake_name, selected_kind
from pernocta.model.records import Connection, Element, Instance, Invariant, Port, View
from pernocta.problems import Finding
from pernocta.project import ProjectResult, load_project, lock_packs
from pernocta.registry.directory import default_packs_dir, scan
from pernocta.registry.lock import read_lock, write_lock
from pernocta.registry.selection import select
from pernocta.requirements import DIRECTORY as REQUIREMENTS_DIR
from pernocta.requirements import KINDS as REQUIREMENT_KINDS
from pernocta.requirements import file_slug, links, new_file_text, render_html
from pernocta.store import LoadError, ModelStore
from pernocta.store.config import load_config
from pernocta.store.files import emit_record
from pernocta.store.specs import CONNECTION, ELEMENT, INSTANCE, INVARIANT, PORT, VIEW, RecordSpec
from pernocta.vocabulary import PROJECT

PERNOCTA_DIR = "pernocta"
CONFIG = "pernocta.toml"
MODEL = "model"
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
_ID = re.compile(r"[EPCIVRTepcivrt]-[0-9A-Za-z]{8}")
EXPORT_FORMATS = ("likec4",)
_TEMPLATE_REF = re.compile(r"([a-z][a-z0-9]*(?:_[a-z0-9]+)*):([EPCITepcit]-[0-9A-Za-z]{8})")
_PORT_PATH = re.compile(r"([a-z0-9_.]+):([a-z][a-z0-9_]*)")


@dataclass(frozen=True)
class Actor:
    """Who makes a change (api.md §7): a person, or an agent with its host and model."""

    kind: Literal["person", "agent"]
    name: str
    model: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("person", "agent"):
            raise UsageError(f"an actor is a person or an agent, not {self.kind!r}")
        if not self.name:
            raise UsageError("an actor has a name")


def open_project(start: Path | None = None, packs_dir: Path | None = None) -> Session:
    """The project in `start` or the nearest directory above it (api.md §2)."""
    begin = (start or Path.cwd()).resolve()
    for directory in (begin, *begin.parents):
        if directory.name == PERNOCTA_DIR and (directory / CONFIG).is_file():
            return Session(directory, packs_dir)
        if (directory / PERNOCTA_DIR / CONFIG).is_file():
            return Session(directory / PERNOCTA_DIR, packs_dir)
    raise ProjectNotFound(begin)


def init(directory: Path, name: str = "project", actor: Actor | None = None) -> InitResult:
    """A new, empty project in `directory` (api.md §4.1); nothing else is read or changed."""
    del actor  # recorded by the change journal, which doesn't exist yet (api.md §7)
    if not is_snake_name(name):
        raise UsageError(f"a project name is snake_case, not {name!r}")
    root = directory / PERNOCTA_DIR
    if root.exists():
        raise AlreadyExists(root)
    (root / MODEL).mkdir(parents=True)
    (root / CONFIG).write_text(
        "# pernocta project configuration. Format: docs/spec/record-format.md, version 1.\n"
        "format = 1\n\n"
        "[project]\n"
        f'name = "{name}"\n\n'
        "[packs]\n",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text(".cache/\n", encoding="utf-8")
    write_lock(root, [])
    written = (CONFIG, ".gitignore", MODEL, "packs.lock")
    return InitResult(tuple(f"{PERNOCTA_DIR}/{path}" for path in written))


@dataclass(frozen=True)
class _Space:
    """Where a record lives: the model, or one owner's template context."""

    context: str  # "model", or the owner
    model: Model


class Session:
    """One project. Every operation sees the files as they are when it starts (api.md §2).
    A session keeps what it loaded, and loads again only what changed (`pernocta.files`)."""

    def __init__(self, pernocta_dir: Path, packs_dir: Path | None = None) -> None:
        self.dir = pernocta_dir
        self.packs_dir = packs_dir or default_packs_dir()
        self._cache = files.Cache()
        self._revisions = revisions.Revisions()

    # ---- loading

    def _load(self) -> ProjectResult:
        cache = self._cache
        if cache.valid() and isinstance(cache.result, ProjectResult):
            return cache.result
        try:
            with cache.loading():
                result = load_project(self.dir, self.packs_dir)
        except LoadError as error:
            self._revisions.failed(error.problems)
            raise ProjectLoadError(error.problems) from error
        cache.keep(result)
        self._revisions.loaded(self, result, cache.recording)
        return result

    # ---- revisions (api.md §4.13)

    def refresh(self) -> RevisionResult | None:
        """Load again if anything changed; the new revision, if that made one."""
        before = self._revisions.number
        with contextlib.suppress(ProjectLoadError):
            self._load()
        current = self._revisions.current
        return current if current is not None and current.number != before else None

    def revision(self) -> RevisionResult:
        """The current revision, after looking for changes."""
        self.refresh()
        current = self._revisions.current
        assert current is not None
        return current

    def changes(self, since: int) -> ChangesResult:
        """The revisions after `since`; `reset` if it is too old to say."""
        self.refresh()
        return self._revisions.since(since)

    def watch(
        self, stop: threading.Event | None = None, step_ms: int = 100
    ) -> Iterator[RevisionResult]:
        """Revisions as files change on disk, until `stop` is set, starting with one made
        since the session's last load, if it had one. Events are gathered until `step_ms`
        pass without one; once a second, the session also looks for changes nothing
        signalled. Not thread-safe: use the session only from this thread."""
        loaded = self._revisions.current is not None
        if (first := self.refresh()) is not None and loaded:
            yield first
        while stop is None or not stop.is_set():
            watched = self.watched()
            for _ in watchfiles.watch(
                *watched,
                step=step_ms,
                stop_event=stop,
                recursive=False,
                rust_timeout=1000,
                yield_on_timeout=True,
            ):
                revision = self.refresh()
                if revision is not None:
                    yield revision
                if self.watched() != watched:
                    break  # the inputs moved: watch the new set

    def watched(self) -> list[Path]:
        """The directories `watch` watches: those of every file the last load read."""
        recording = self._cache.recording or self._revisions.good_recording
        found = recording.directories() if recording is not None else set[Path]()
        found.add(self.dir)
        source = grammars.current()
        if isinstance(source, grammars.LanguagePack) and source.cache_dir.is_dir():
            found.add(source.cache_dir)
        return sorted(p for p in found if p.is_dir())

    def _memos(self) -> AbstractContextManager[None]:
        """Loads of files as they would be (a write's check) share the session's memos,
        but say nothing about the files on disk, so they aren't recorded."""
        return self._cache.loading(record=False)

    def _spaces(self, project: ProjectResult) -> list[_Space]:
        return [
            _Space("model", project.project.model),
            *(_Space(owner, c.model) for owner, c in sorted(project.registry.templates.items())),
        ]

    # ---- references (api.md §3)

    def resolve(self, ref: str) -> Ref:
        project = self._load()
        resolved = self._resolve(project, ref)
        return Ref(resolved.id, resolved.record_type, resolved.context, resolved.path, ref)

    def _resolve(self, project: ProjectResult, ref: str) -> Ref:
        text = ref.strip()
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
            if key not in _table(context.model, record_type):
                raise UnknownReference(ref, f"no {record_type} {key} in {owner}'s templates")
            return self._ref(context.model, owner, record_type, key)
        if _ID.fullmatch(text):
            key = normalize_id(text)
            if key.startswith("R-"):
                if key not in project.project.requirements:
                    raise UnknownReference(ref, f"no requirement {key}")
                return Ref(key, "requirement", "model", None)
            record_type = PREFIXES[key[0]]
            if key not in _table(model, record_type):
                raise UnknownReference(ref, f"no {record_type} {key} in the model")
            return self._ref(model, "model", record_type, key)
        if match := _PORT_PATH.fullmatch(text):
            element = self._element_by_path(model, match.group(1), ref)
            for port_id in model.ports_of(element):
                if model.ports[port_id].name == match.group(2):
                    return self._ref(model, "model", "port", port_id)
            raise UnknownReference(ref, f"no port {match.group(2)!r} on {match.group(1)}")
        return self._ref(model, "model", "element", self._element_by_path(model, text, ref))

    def _element_by_path(self, model: Model, path: str, ref: str) -> str:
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

    def _ref(self, model: Model, context: str, record_type: str, key: str) -> Ref:
        if record_type in names.NAME_TYPES:
            return names.ref(record_type, key)
        if record_type == "element":
            path = model.path(key)
        elif record_type == "port":
            path = model.port_path(key)
        else:
            path = None
        return Ref(key, record_type, context, path)

    # ---- check (api.md §4.2)

    def check(
        self,
        refs: Iterable[str] = (),
        select: Iterable[str] = (),
        ignore: Iterable[str] = (),
        stats: bool = False,
    ) -> CheckResult:
        project = self._load()
        findings = project.findings
        sizes = model_stats(project.project, project.code, findings) if stats else None
        wanted, unwanted = set(select), set(ignore)
        if wanted:
            findings = tuple(f for f in findings if f.code in wanted)
        if unwanted:
            findings = tuple(f for f in findings if f.code not in unwanted)
        scoped = list(refs)
        if scoped:
            records: set[str] = set()
            for ref in scoped:
                records |= self._scope(project, self._resolve(project, ref))
            findings = tuple(f for f in findings if f.location.record in records)
        return CheckResult(findings, sizes)

    def _scope(self, project: ProjectResult, ref: Ref) -> set[str]:
        """The records a reference covers (cli.md §5.2)."""
        if ref.context == names.REGISTRY:
            return {ref.id}
        model = self._space_model(project, ref.context)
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

    def _space_model(self, project: ProjectResult, context: str) -> Model:
        if context == "model":
            return project.project.model
        return project.registry.templates[context].model

    # ---- get (api.md §4.3)

    def get(self, ref: str, depth: int = 1) -> GetResult:
        if depth < 0:
            raise UsageError("depth is 0 or more")
        project = self._load()
        resolved = self._resolve(project, ref)
        if resolved.record_type == "requirement":
            return self._get_requirement(project, resolved, depth)
        if resolved.context == names.REGISTRY:
            return names.get(project, resolved, depth)
        model = self._space_model(project, resolved.context)
        record = _lookup(model, resolved.record_type, resolved.id)
        neighbourhood = (
            self._neighbourhood(project, model, resolved, record, depth) if depth > 0 else {}
        )
        findings = tuple(f for f in project.findings if f.location.record == resolved.id)
        return GetResult(
            resolved, record_json(resolved.record_type, record), neighbourhood, findings
        )

    def _get_requirement(self, project: ProjectResult, ref: Ref, depth: int) -> GetResult:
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
                    for reference in sorted(item.satisfies):
                        key, _, section = reference.partition("#")
                        if key == ref.id:
                            found.append(
                                {
                                    "ref": self._ref(model, "model", record_type, item.id).object(),
                                    "section": section or None,
                                }
                            )
                return found

            def requirement_ref(key: str) -> Json:
                return {"id": key, "record_type": "requirement", "context": "model", "path": None}

            neighbourhood = {
                "satisfied_by": linked(model.elements.values(), "element"),
                "invariants": linked(model.invariants.values(), "invariant"),
                "parent": None
                if requirement.parent is None
                else requirement_ref(requirement.parent),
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
        self,
        project: ProjectResult,
        model: Model,
        ref: Ref,
        record: Element | Port | Connection | Invariant | Instance | View,
        depth: int,
    ) -> Json:
        context = ref.context

        def obj(record_type: str, key: str) -> Json:
            return self._ref(model, context, record_type, key).object()

        found: Json = {}
        match record:
            case Element():
                found["parent"] = None if record.parent is None else obj("element", record.parent)
                found["children"] = self._children(model, context, record.id, depth)
                found["ports"] = [self._port(model, context, p) for p in model.ports_of(record.id)]
                found["requirements"] = [
                    {"ref": r, "uri": f"pernocta://requirement/{r.split('#')[0]}"}
                    for r in sorted(record.satisfies)
                ]
                found["code"] = [self._code(project, b) for b in sorted(record.binds)]
            case Port():
                found["element"] = obj("element", record.element)
                found["connections"] = self._port(model, context, record.id)["connections"]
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
                found["images"] = self._images(project, ref)
        if not isinstance(record, View | Instance):
            found["templates"] = [
                {
                    "of": self._template_ref(project, entry.of),
                    "instance": obj("instance", entry.instance),
                }
                for entry in sorted(record.templates, key=lambda e: (e.of, e.instance))
            ]
            found["images"] = self._images(project, ref)
        if isinstance(record, Element | Port):
            element_kinds = project.registry.kind_domain("element")
            found["invariants"] = [
                obj("invariant", i.id)
                for i in sorted(model.invariants.values(), key=lambda i: i.id)
                if record.id
                in members(
                    model, i.from_refs | i.to_refs | i.within | i.unless_through, element_kinds
                )
            ]
        return found

    def _children(self, model: Model, context: str, element: str, depth: int) -> list[Json]:
        children: list[Json] = []
        for child in model.children(element):
            entry = self._ref(model, context, "element", child).object()
            if depth > 1:
                entry["children"] = self._children(model, context, child, depth - 1)
            children.append(entry)
        return children

    def _port(self, model: Model, context: str, port_id: str) -> Json:
        port = model.ports[port_id]
        connections: list[Json] = []
        for connection_id in model.connections_of(port_id):
            connection = model.connections[connection_id]
            peer = connection.to_port if connection.from_port == port_id else connection.from_port
            connections.append(
                {
                    "ref": self._ref(model, context, "connection", connection_id).object(),
                    "peer": self._ref(model, context, "port", peer).object()
                    if peer in model.ports
                    else {"id": peer, "record_type": "port", "context": context, "path": None},
                }
            )
        return {
            "ref": self._ref(model, context, "port", port_id).object(),
            "direction": port.direction,
            "connections": connections,
        }

    def _template_ref(self, project: ProjectResult, reference: str) -> Json:
        owner, _, key = reference.partition(":")
        context = project.registry.templates.get(owner)
        record_type = PREFIXES[key[0]]
        if context is None or key not in _table(context.model, record_type):
            return {"id": key, "record_type": record_type, "context": owner, "path": None}
        return self._ref(context.model, owner, record_type, key).object()

    def _images(self, project: ProjectResult, ref: Ref) -> list[Json]:
        """What follows this record: for a template record, its images; for an instance,
        every image in it."""
        reference = f"{ref.context}:{ref.id}"
        images: list[Json] = []
        for space in self._spaces(project):
            for record_type in ("element", "port", "connection", "invariant"):
                for key, record in sorted(_table(space.model, record_type).items()):
                    for entry in sorted(record.templates, key=lambda e: (e.of, e.instance)):
                        follows = ref.context != "model" and entry.of == reference
                        inside = (
                            ref.record_type == "instance"
                            and space.context == ref.context
                            and entry.instance == ref.id
                        )
                        if follows or inside:
                            images.append(
                                {
                                    "ref": self._ref(
                                        space.model, space.context, record_type, key
                                    ).object(),
                                    "of": entry.of,
                                    "instance": entry.instance,
                                }
                            )
        return images

    def _code(self, project: ProjectResult, binding: str) -> Json:
        """Where a binding's code is (api.md §4.3): `path:` globs resolve to files, symbols
        to the definitions their pack finds, each with its range and its name's range."""
        scheme, _, value = binding.partition(":")
        root = project.project.config.root
        locations: list[Json] = []
        answer: str | None = None
        if scheme == "path":
            files = matching_files(root, value)
            answer = "yes" if files else "no"
            for file in files:
                locations.append(
                    {
                        "file": file,
                        "uri": (root / file).resolve().as_uri(),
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
                        "uri": (root / d.file).resolve().as_uri(),
                        "range": _range_json(d.range),
                        "name_range": _range_json(d.name_range),
                        "kind": d.kind,
                    }
                )
        return {"binding": binding, "resolves": answer, "locations": locations}

    # ---- list (api.md §4.4)

    def list(
        self,
        record_type: str,
        context: str = "model",
        cursor: str | None = None,
        limit: int = 100,
        query: str | None = None,
    ) -> ListResult:
        """Records of one type, a page at a time, sorted by key. `query` keeps those whose ID,
        name, path, title or description contains it, ignoring case (api.md §4.4)."""
        if query is None or not query.strip():
            return self._list(record_type, context, cursor, limit)
        if limit < 1:
            raise UsageError("limit is 1 or more")
        wanted = query.strip().casefold()
        everything = self._list(record_type, context, None, sys.maxsize).items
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

    def _list(self, record_type: str, context: str, cursor: str | None, limit: int) -> ListResult:
        if record_type not in (*SPECS, "requirement", *names.NAME_TYPES):
            known = ", ".join((*SPECS, "requirement", *names.NAME_TYPES))
            raise UsageError(f"no record type {record_type!r}: one of {known}")
        if limit < 1:
            raise UsageError("limit is 1 or more")
        project = self._load()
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
        model = self._space_model(project, context)
        if record_type == "view" and context != "model":
            keys: list[str] = []
        else:
            keys = sorted(_table(model, record_type))
        start = cursor or ""
        page = [k for k in keys if k >= start][: limit + 1]
        items: list[Json] = []
        for key in page[:limit]:
            item = self._ref(model, context, record_type, key).object()
            record = _lookup(model, record_type, key)
            for field in ("name", "description"):
                if (value := getattr(record, field, None)) is not None:
                    item[field] = value
            items.append(item)
        return ListResult(tuple(items), page[limit] if len(page) > limit else None)

    # ---- context for a change (api.md §4.16)

    def context_for_change(
        self, ref: str, limit: int = change_context.DEFAULT_LIMIT
    ) -> ContextResult:
        """What an agent needs before changing the code of an element, of a requirement's
        elements, or of a view's, within `limit` characters of JSON."""
        return change_context.context_for_change(self, ref, limit)

    # ---- export (api.md §4.17, ADR 0027)

    def export(self, format: str, view: str | None = None, out: Path | None = None) -> ExportResult:
        """The model as files another tool draws, for `out` (by default
        `pernocta/.cache/<format>/`). Only `view`'s view, if given."""
        if format not in EXPORT_FORMATS:
            raise UsageError(f"no export format {format!r}: {', '.join(EXPORT_FORMATS)}")
        project = self._load()
        model = project.project.model
        if view is None:
            views = tuple(model.views.values())
        else:
            ref = self._resolve(project, view if view.startswith("view:") else f"view:{view}")
            views = (model.views[ref.id],)
        target = (out or self.dir / ".cache" / format).resolve()
        source = likec4.Source(
            project.project.config.name or self.dir.resolve().parent.name,
            model,
            project.project.requirements,
            project.findings,
            self.dir.resolve(),
            target,
            views,
            stats=model_stats(project.project, project.code, project.findings),
            icon=functools.partial(names.icon_text, project),
            ancestors=project.registry.kind_ancestors,
        )
        return ExportResult(format, target, likec4.export(source))

    # ---- writing records (api.md §4.9)

    def create(
        self,
        record_type: str,
        fields: Mapping[str, object],
        context: str = "model",
        actor: Actor | None = None,
        view: str | None = None,
    ) -> WriteResult:
        """Add a record; pernocta assigns its ID. An element is added to `view`, or else to
        its parent's primary view, if the view wouldn't draw it anyway (ADR 0021 §5)."""
        del actor  # for the change journal (api.md §7)
        return writes.create(self, record_type, fields, context, view)

    def update(
        self,
        ref: str,
        set: Mapping[str, object] | None = None,
        unset: Iterable[str] = (),
        actor: Actor | None = None,
    ) -> WriteResult:
        """Replace some of a record's fields, and remove others."""
        del actor  # for the change journal (api.md §7)
        return writes.update(self, ref, set or {}, unset)

    def remove(self, ref: str, actor: Actor | None = None) -> WriteResult:
        """Remove a record, with the ports and connections that can't exist without it."""
        del actor  # for the change journal (api.md §7)
        return writes.remove(self, ref)

    def use_template(
        self,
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
        return writes.use_template(
            self, template, parent, assign or {}, copy, context, lifecycle_status
        )

    # ---- requirements (api.md §4.8)

    def new_requirement(
        self, title: str, kind: str, parent: str | None = None, actor: Actor | None = None
    ) -> NewRequirementResult:
        """A new requirement file, with front matter and an empty body (record-format §7)."""
        del actor  # for the change journal (api.md §7)
        if not title.strip() or "\n" in title:
            raise UsageError("a requirement's title is one line of text")
        if kind not in REQUIREMENT_KINDS:
            raise UsageError(f"a requirement's kind is one of {', '.join(REQUIREMENT_KINDS)}")
        store = ModelStore(self.dir)
        try:
            loaded = store.load()
        except LoadError as error:
            raise ProjectLoadError(error.problems) from error
        parent_id = None
        if parent is not None:
            parent_id = normalize_id(parent) if _ID.fullmatch(parent.strip()) else parent
            if parent_id not in loaded.requirements:
                raise UnknownReference(parent, f"no requirement {parent_id}")
        key = new_id("R", loaded.requirements.keys())
        file = REQUIREMENTS_DIR / f"{key}-{file_slug(title)}.md"
        if (self.dir / file).exists():
            raise AlreadyExists(self.dir / file)
        store.write_texts({file: new_file_text(key, title.strip(), kind, parent_id)})
        return NewRequirementResult(key, file.as_posix())

    # ---- format (api.md §4.5)

    def format(self, check_only: bool = False, actor: Actor | None = None) -> FormatResult:
        del actor  # for the change journal (api.md §7)
        store = ModelStore(self.dir)
        before = self._files()
        try:
            loaded = store.load()
        except LoadError as error:
            raise ProjectLoadError(error.problems) from error
        rendered = store.render(loaded.model, loaded.config, loaded.templates)
        # Requirement files: only their generated blocks (record-format §7.2).
        rendered |= links.rendered(
            loaded.model, loaded.requirements, store.placement(loaded.model, loaded.config)
        )
        rewritten = sorted(
            path.as_posix()
            for path in set(before) | set(rendered)
            if before.get(path) != rendered.get(path)
        )
        if check_only or not rewritten:
            return FormatResult(tuple(rewritten), not rewritten, check_only)
        now = self._files()
        if now != before:
            raise StaleWrite(
                sorted(p.as_posix() for p in set(before) | set(now) if before.get(p) != now.get(p))
            )
        store.save(loaded.model, loaded.templates)
        return FormatResult(tuple(rewritten), False)

    def _files(self) -> dict[Path, str]:
        """The model, template and requirement files, by path relative to `pernocta/`."""
        found: dict[Path, str] = {}
        for directory, pattern in (
            ("model", "*.toml"),
            ("templates", "*.toml"),
            ("requirements", "*.md"),
        ):
            for path in sorted((self.dir / directory).rglob(pattern)):
                found[path.relative_to(self.dir)] = path.read_text(encoding="utf-8")
        return found

    # ---- packs (api.md §4.6)

    def lock(self, actor: Actor | None = None) -> LockResult:
        del actor  # for the change journal (api.md §7)
        try:
            result = lock_packs(self.dir, self.packs_dir)
        except LoadError as error:
            raise ProjectLoadError(error.problems) from error
        return LockResult(result.changed, result.locked, result.findings)

    def packs(self) -> PacksResult:
        try:
            config = load_config(self.dir)
            lock = read_lock(self.dir)
        except LoadError as error:
            raise ProjectLoadError(error.problems) from error
        index = scan(self.packs_dir)
        selection = select(config.packs, index, lock)
        locked = {} if lock is None else {e.id: e.version for e in lock[0]}
        stale = any(f.code in ("K9", "K10") for f in selection.findings)
        ids = sorted(set(config.packs) | set(selection.chosen) | set(locked))
        statuses: list[PackStatus] = []
        for pack_id in ids:
            chosen = selection.chosen.get(pack_id)
            statuses.append(
                PackStatus(
                    id=pack_id,
                    range=config.packs.get(pack_id),
                    locked=locked.get(pack_id),
                    installed=tuple(str(i.version) for i in index.packs.get(pack_id, ())),
                    current=not stale
                    and chosen is not None
                    and locked.get(pack_id) == str(chosen.version),
                )
            )
        return PacksResult(tuple(statuses))

    # ---- grammars (api.md §4.11)

    def fetch(self) -> FetchResult:
        """Download the grammars the project's packs read: the one operation that uses the
        network (ADR 0020 §1)."""
        project = self._load()
        wanted = sorted(
            {d.grammar for p in project.packs for d in p.domains.values() if d.grammar is not None}
        )
        source = grammars.current()
        if not isinstance(source, grammars.LanguagePack):
            raise UsageError("this session's grammars are given, not fetched")
        label = f"tree-sitter-language-pack {grammars.PACKAGE_VERSION}"
        try:
            fetched, present = source.fetch(wanted)
        except grammars.GrammarUnavailable as error:
            raise UsageError(str(error)) from error
        except Exception as error:  # the package's download errors
            raise FetchFailed(
                f"grammars couldn't be fetched ({label}): {type(error).__name__}: {error}"
            ) from error
        self.refresh()  # what was unknown for want of a grammar may be known now
        return FetchResult(tuple(fetched), tuple(present), label)

    # ---- resources (api.md §5)

    def read_resource(self, uri: str, media_type: str | None = None) -> ResourceResult:
        """A resource (§5). `media_type` asks for another form: `text/html` renders a
        requirement (ADR 0024 §7)."""
        if media_type is not None:
            wanted = re.fullmatch(r"pernocta://requirement/(\S+)", uri)
            if media_type == "text/html" and wanted:
                project = self._load()
                key = self._resolve(project, wanted.group(1)).id
                html = render_html(project.project.requirements[key])
                return ResourceResult(uri, "text/html", html)
            found = self.read_resource(uri)
            if media_type != found.mime_type:
                raise UsageError(f"{uri} is read as {found.mime_type}, not {media_type}")
            return found
        if uri == "pernocta://findings":
            text = json.dumps(self.check().to_json(), ensure_ascii=False)
            return ResourceResult(uri, "application/json", text)
        match = re.fullmatch(
            r"pernocta://(element|port|connection|invariant|instance|view)/(\S+)", uri
        )
        template = re.fullmatch(r"pernocta://template/([a-z0-9_]+)/(\S+)", uri)
        if match:
            ref = match.group(2)
        elif template:
            ref = f"{template.group(1)}:{template.group(2)}"
        elif named := re.fullmatch(r"pernocta://(kind|type|domain)/(\S+)", uri):
            ref = f"{named.group(1)}:{named.group(2)}"
        elif icon := re.fullmatch(r"pernocta://icon/(\S+)", uri):
            return names.icon(self._load(), uri, icon.group(1))
        elif requirement := re.fullmatch(r"pernocta://requirement/(\S+)", uri):
            project = self._load()
            key = self._resolve(project, requirement.group(1)).id
            text = project.project.requirements[key].text
            return ResourceResult(uri, "text/markdown", text)
        else:
            raise UnknownReference(uri, "no pernocta resource has that URI")
        text = json.dumps(self.get(ref).to_json(), ensure_ascii=False)
        return ResourceResult(uri, "application/json", text)


# ---- records


def _range_json(span: Range) -> Json:
    return {
        "start": {"line": span.start.line, "column": span.start.column},
        "end": {"line": span.end.line, "column": span.end.column},
    }


def _table(model: Model, record_type: str) -> dict[str, Any]:
    return {
        "element": dict(model.elements),
        "port": dict(model.ports),
        "connection": dict(model.connections),
        "invariant": dict(model.invariants),
        "instance": dict(model.instances),
        "view": dict(model.views),
    }[record_type]


def _lookup(model: Model, record_type: str, key: str) -> Any:
    return _table(model, record_type)[key]


def record_json(record_type: str, record: object) -> Json:
    """A record's table as its file holds it (api.md §4.3), read as JSON."""
    spec = SPECS[record_type]
    table: Json = tomllib.loads(emit_record(spec, record))[spec.type][0]
    return table


__all__ = ["PROJECT", "Actor", "Finding", "Session", "init", "open_project"]
