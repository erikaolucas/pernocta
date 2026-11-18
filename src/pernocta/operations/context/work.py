"""`context_for_change` (api.md §4.16, ADR 0028 §2): what an agent needs before changing the
code of one element, a requirement's elements, or a view's, in one result of bounded size.

For each element, in this order, which is also the order of priority when the result must
be cut: its record, the requirements it satisfies (as links, never their text), the
invariants it takes part in (stated in words, with whether they hold), the findings on it
and on what it covers, its ports and their connections, its neighbours' ports, where its
code is, the templates it follows, and its children. What doesn't fit within `limit` is
listed as omitted, with how to ask for it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from pernocta.api import reading
from pernocta.api.errors import UsageError
from pernocta.api.results import Ref, Result, finding_json
from pernocta.api.uris import uri
from pernocta.check.invariants import members
from pernocta.model.model import Model
from pernocta.model.names import selected_kind
from pernocta.model.records import Element, Invariant, Port
from pernocta.problems import Finding
from pernocta.project import ProjectResult
from pernocta.views import drawn

if TYPE_CHECKING:
    from pernocta.api.session import Session

type Json = dict[str, Any]

DEFAULT_LIMIT = 30_000  # characters of JSON (ADR 0028 §2)
SMALLEST_LIMIT = 2_000
PORT_FIELDS = ("direction", "kinds", "type", "description")


@dataclass(frozen=True)
class ContextResult(Result):
    """What an agent needs before a change (api.md §4.16): for each element, its record,
    requirements as links, invariants in words, findings, ports, neighbours, code,
    templates and children, within `limit` characters of JSON, and what was left out."""

    ref: Ref
    limit: int
    size: int
    requirement: Json | None  # for a requirement: it, its parent and children, as links
    elements: tuple[Json, ...]
    omitted: tuple[Json, ...]

    def body(self) -> Json:
        return {
            "ref": self.ref.object(),
            "limit": self.limit,
            "size": self.size,
            "requirement": self.requirement,
            "elements": list(self.elements),
            "omitted": list(self.omitted),
        }

    def summary(self) -> str:
        cut = f", {len(self.omitted)} parts omitted" if self.omitted else ""
        count = len(self.elements)
        return f"context for {self.ref.summary()}: {count} element{'s' * (count != 1)}{cut}"


class _Budget:
    """Characters of JSON left, spent item by item. Once an item doesn't fit, nothing more
    is taken, so what a result holds is a prefix of what it would hold uncut."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self.full = False

    def take(self, item: object, force: bool = False) -> bool:
        size = len(json.dumps(item, ensure_ascii=False)) + 2
        if not force and (self.full or self.used + size > self.limit):
            self.full = True
            return False
        self.used += size
        return True


def context_for_change(session: Session, ref: str, limit: int = DEFAULT_LIMIT) -> ContextResult:
    if limit < SMALLEST_LIMIT:
        raise UsageError(f"`limit` is {SMALLEST_LIMIT} characters or more")
    project = session.load()
    focus = reading.resolve(project, ref)
    if focus.context != "model" and focus.record_type != "requirement":
        raise UsageError("context is for the model's elements, requirements and views")
    model = project.project.model
    if focus.record_type == "element":
        elements = [focus.id]
    elif focus.record_type == "requirement":
        elements = [
            e.id
            for e in sorted(model.elements.values(), key=lambda e: e.id)
            if any(s.split("#")[0] == focus.id for s in e.satisfies)
        ]
    elif focus.record_type == "view":
        elements = sorted(drawn(model, model.views[focus.id]))
    else:
        raise UsageError(
            f"context is for an element, a requirement or a view, not a {focus.record_type}"
        )
    # The budget counts items, not the result around them, so the result is measured and,
    # if it is over the limit, built again with less to spend.
    budget = limit
    while True:
        builder = _Builder(project, model, _Budget(budget), focus)
        requirement = (
            builder.requirement_focus(focus.id) if focus.record_type == "requirement" else None
        )
        built = builder.elements(elements)
        result = _sized(
            ContextResult(focus, limit, 0, requirement, tuple(built), tuple(builder.omitted))
        )
        size = result.size
        if size <= limit or budget <= SMALLEST_LIMIT // 2:
            return result
        budget = max(SMALLEST_LIMIT // 2, budget - (size - limit) - 200)


def _sized(result: ContextResult) -> ContextResult:
    """The result with `size` its own exact length, which depends on its own digits."""
    while True:
        size = len(json.dumps(result.body(), ensure_ascii=False))
        if size == result.size:
            return result
        result = replace(result, size=size)


class _Builder:
    def __init__(self, project: ProjectResult, model: Model, budget: _Budget, focus: Ref) -> None:
        self.project = project
        self.model = model
        self.budget = budget
        self.focus = focus
        self.omitted: list[Json] = []

    # ---- references

    def ref(self, record_type: str, key: str) -> Json:
        return reading.reference(self.model, "model", record_type, key).object()

    def name(self, key: str) -> str:
        """An element or port by path, or by ID when it has none."""
        model = self.model
        path = model.path(key) if key in model.elements else model.port_path(key)
        return path or key

    def _names(self, keys: Iterable[str]) -> str:
        shown = [
            f"every element of kind `{kind}`" if (kind := selected_kind(k)) else self.name(k)
            for k in sorted(keys)
        ]
        return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " or " + shown[-1]

    # ---- requirements, as links

    def requirement_link(self, key: str, sections: Iterable[str] = ()) -> Json:
        found = self.project.project.requirements.get(key)
        link: Json = {"id": key, "uri": uri("requirement", key)}
        if found is None:
            return {**link, "title": None, "kind": None, "file": None, "sections": []}
        slugs = found.slugs
        return {
            **link,
            "title": found.title,
            "kind": found.kind,
            "file": found.file.as_posix(),
            "sections": [
                {"slug": s, "text": slugs[s].text, "line": slugs[s].line}
                for s in sorted(sections)
                if s in slugs
            ],
        }

    def requirement_focus(self, key: str) -> Json:
        requirements = self.project.project.requirements
        found = requirements[key]
        link = self.requirement_link(key, [h.slug for h in found.headings])
        focus = {
            **link,
            "parent": None if found.parent is None else self.requirement_link(found.parent),
            "children": [
                self.requirement_link(k)
                for k in sorted(requirements)
                if requirements[k].parent == key
            ],
        }
        self.budget.take(focus, force=True)
        return focus

    # ---- elements

    def elements(self, keys: list[str]) -> list[Json]:
        built: list[Json] = []
        for index, key in enumerate(keys):
            context = None if self.budget.full else self.element(key, first=index == 0)
            if context is None:
                rest = keys[index:]
                self.omitted.append(
                    {
                        "element": None,
                        "what": "elements",
                        "count": len(rest),
                        "refs": [self.ref("element", k) for k in rest],
                        "ask": "context_for_change on each, or a larger limit",
                    }
                )
                break
            built.append(context)
        return built

    def element(self, key: str, first: bool) -> Json | None:
        """One element's context, or None if not even its record fits (the first's always
        does)."""
        model = self.model
        element = model.elements[key]
        ref = self.ref("element", key)
        shown = ref.get("path") or key
        context: Json = {"ref": ref}
        record = reading.record_json("element", element)
        if not self.budget.take({"ref": ref, "record": record}, force=first):
            return None
        context["record"] = record
        context["parent"] = None if element.parent is None else self.ref("element", element.parent)
        sections: list[tuple[str, list[Json], str]] = [
            ("requirements", self._requirements(element), f"get {shown}"),
            ("invariants", self._invariants(key), f"get {shown}"),
            ("findings", self._findings(key), f"check {shown}"),
            ("ports", self._ports(key), f"get {shown}"),
            ("neighbours", self._neighbours(key), f"get {shown}"),
            ("code", self._code(key), f"get {shown}"),
            ("templates", self._templates(element), f"get {shown}"),
            ("children", [self.ref("element", c) for c in model.children(key)], f"get {shown}"),
        ]
        for section, items, ask in sections:
            kept: list[Json] = []
            for item in items:
                if not self.budget.take(item):
                    break
                kept.append(item)
            context[section] = kept
            if len(kept) < len(items):
                self.omitted.append(
                    {
                        "element": ref,
                        "what": section,
                        "count": len(items) - len(kept),
                        "refs": [],
                        "ask": f"{ask}, or a larger limit",
                    }
                )
        return context

    def _requirements(self, element: Element) -> list[Json]:
        sections: dict[str, set[str]] = {}
        for reference in element.satisfies:
            key, _, slug = reference.partition("#")
            sections.setdefault(key, set())
            if slug:
                sections[key].add(slug)
        return [self.requirement_link(k, sections[k]) for k in sorted(sections)]

    def _covered(self, key: str) -> tuple[set[str], set[str]]:
        """The element with its descendants, and their ports."""
        elements = {key, *self.model.descendants(key)}
        return elements, {p for e in elements for p in self.model.ports_of(e)}

    def _invariants(self, key: str) -> list[Json]:
        """Invariants that name the element, what contains it, what it contains, or its
        ports; then those over a kind its ports may carry, whose paths could pass through
        it."""
        model = self.model
        elements, ports = self._covered(key)
        around = elements | set(model.ancestors(key))
        named: list[tuple[str, Invariant]] = []
        graph: list[tuple[str, Invariant]] = []
        for invariant in sorted(model.invariants.values(), key=lambda i: i.id):
            refs = members(
                model,
                invariant.from_refs
                | invariant.to_refs
                | invariant.within
                | invariant.unless_through,
                self.project.registry.kind_domain("element"),
            )
            if set(refs) & (around | ports):
                named.append(("names it", invariant))
            elif any(_may_carry(model.ports[p], invariant.kind) for p in ports):
                graph.append(("same graph", invariant))
        return [
            {
                "ref": self.ref("invariant", invariant.id),
                "relation": relation,
                "status": self._status(invariant.id),
                "statement": self._statement(invariant),
            }
            for relation, invariant in (*named, *graph)
        ]

    def _status(self, key: str) -> str:
        found = [
            f
            for f in self.project.findings
            if f.code in ("G10", "D10") and f.location.record == key  # the model, the code
        ]
        if any(str(f.severity) == "error" for f in found):
            return "violated"
        return "possibly violated" if found else "holds"

    def _statement(self, invariant: Invariant) -> str:
        kind = f"`{invariant.kind}`"
        if invariant.shape == "no_path":
            text = (
                f"Nothing in {self._names(invariant.from_refs)} reaches "
                f"{self._names(invariant.to_refs)} along {kind} connections"
            )
        else:
            text = f"No path of {kind} connections among {self._names(invariant.within)} is a cycle"
        if invariant.unless_through:
            text += f", except through {self._names(invariant.unless_through)}"
        return text + "."

    def _findings(self, key: str) -> list[Json]:
        covered = reading.scope(self.project, Ref(key, "element", "model", None))
        found: list[Finding] = [f for f in self.project.findings if f.location.record in covered]
        return [finding_json(f) for f in found]

    def _port(self, key: str) -> Json:
        table = reading.record_json("port", self.model.ports[key])
        return {"ref": self.ref("port", key), **{f: table[f] for f in PORT_FIELDS if f in table}}

    def _ports(self, key: str) -> list[Json]:
        """The ports on its boundary, each with its connections leaving the element."""
        model = self.model
        elements, _ = self._covered(key)
        found: list[Json] = []
        for port_id in model.boundary(key):
            port = self._port(port_id)
            connections: list[Json] = []
            for connection_id in model.connections_of(port_id):
                connection = model.connections[connection_id]
                peer = (
                    connection.to_port if connection.from_port == port_id else connection.from_port
                )
                peer_port = model.ports.get(peer)
                if peer_port is not None and peer_port.element in elements:
                    continue  # inside the element
                connections.append(
                    {
                        "ref": self.ref("connection", connection_id),
                        "peer": self.ref("port", peer),
                    }
                )
            found.append({**port, "connections": connections})
        return found

    def _neighbours(self, key: str) -> list[Json]:
        """The elements at the other end of its connections, with their own boundary."""
        model = self.model
        elements, _ = self._covered(key)
        neighbours: set[str] = set()
        for port_id in model.boundary(key):
            for connection_id in model.connections_of(port_id):
                connection = model.connections[connection_id]
                for end in (connection.from_port, connection.to_port):
                    port = model.ports.get(end)
                    if port is not None and port.element not in elements:
                        neighbours.add(port.element)
        return [
            {
                "ref": self.ref("element", n),
                "lifecycle_status": model.elements[n].lifecycle_status,
                **_described(model.elements[n]),
                "ports": [self._port(p) for p in model.boundary(n)],
            }
            for n in sorted(neighbours)
        ]

    def _code(self, key: str) -> list[Json]:
        """Where its code is: its bindings, or for a parent, its descendants'."""
        model = self.model
        found: list[Json] = []
        for owner in (key, *model.descendants(key)):
            for binding in sorted(model.elements[owner].binds):
                code = reading.code_locations(self.project, binding)
                found.append({"element": self.ref("element", owner), **code})
        return found

    def _templates(self, element: Element) -> list[Json]:
        """What it follows, in which instance, and the other elements of that instance."""
        model = self.model
        found: list[Json] = []
        for entry in sorted(element.templates, key=lambda e: (e.of, e.instance)):
            instance = model.instances.get(entry.instance)
            others = [
                self.ref("element", e.id)
                for e in sorted(model.elements.values(), key=lambda e: e.id)
                if e.id != element.id and any(t.instance == entry.instance for t in e.templates)
            ]
            found.append(
                {
                    "of": reading.template_reference(self.project, entry.of),
                    "instance": entry.instance,
                    "template": None if instance is None else instance.template,
                    "with": others,
                }
            )
        return found


def _may_carry(port: Port, kind: str) -> bool:
    """Whether a port may carry connections of `kind`, by name: its kinds include it, or
    aren't known."""
    return kind in port.kinds.must or port.kinds.may is None or kind in port.kinds.may


def _described(record: Element) -> Json:
    """A neighbour's description, where it has one (ADR 0033)."""
    return {} if record.description is None else {"description": record.description}
