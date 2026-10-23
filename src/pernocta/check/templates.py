"""Template checks (slice 1 step 4e; ADR 0017 §2–§6): the mapping, conformance, and flows.

| Code | Finding |
|---|---|
| D7 | (also) a template reference to a record nothing defines |
| M1 | A broken mapping (error): an entry naming the wrong `root`, an image in the wrong |
|    | place, or two images of one template record in one instance |
| M2 | An incomplete instance: template records with no image (warning) |
| M3 | A template that follows itself, directly or through other templates (error) |
| G5 | An image's kinds outside its template's |
| G6 | An image's type outside its template's |
| G7 | An image's output affected by more than its template's allows: an error for a |
|    | written list, which is exact (ADR 0018), a warning for an absent one |
| G8 | An invariant's copy weaker than its template |
| G9 | A connection's type against its producing and consuming ports' types |

Every record that follows a template names, in its own `templates` entry, the template
record it is an image of and its instance's root, so the mapping is checked entry by entry:
grouped by root and template record, counted, placed, and compared. Nothing is inferred.

Conformance is containment (ADR 0017 §3): everything an image allows, its template allows.
Graded as in partial-knowledge §5: a definite problem is an error, a possible one a warning,
or info when the doubt is an open decision (`basis = "open"`). Inside template contexts,
which are general on purpose, only errors are reported (ADR 0017 §1).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

from pernocta.model.model import Model
from pernocta.model.records import (
    Connection,
    Element,
    Interval,
    Invariant,
    NameSet,
    Port,
    TemplateEntry,
)
from pernocta.registry import Registry
from pernocta.registry.registry import TemplateContext, TemplateRecord
from pernocta.sets.bounds import Bounds, Grade, bounds_from_interval, contained, grade_flow
from pernocta.sets.logic import Answer, Verdict
from pernocta.sets.names import NameSets
from pernocta.store import LoadResult
from pernocta.store.problems import Finding, Location, Severity
from pernocta.types import TypeEngine, TypeExpr, parse_type
from pernocta.vocabulary import PROJECT, UNMODELLED

RECORD_TYPES = ("element", "port", "connection", "invariant")


@dataclass(frozen=True)
class _Space:
    """A set of records that may follow templates: the model, or a template context."""

    model: Model
    locate: Callable[[str, str], Location]
    owner: str  # whose paths its type expressions use
    definite_only: bool  # a template context: only errors are reported


def template_findings(project: LoadResult, registry: Registry) -> list[Finding]:
    return _Checker(project, registry).run()


def _records(model: Model) -> Iterator[tuple[str, TemplateRecord]]:
    for record_type, records in zip(
        RECORD_TYPES,
        (model.elements, model.ports, model.connections, model.invariants),
        strict=True,
    ):
        for key in sorted(records):
            yield record_type, records[key]


def _lookup(model: Model, record_type: str, key: str) -> TemplateRecord | None:
    table: dict[str, dict[str, TemplateRecord]] = {
        "element": dict(model.elements),
        "port": dict(model.ports),
        "connection": dict(model.connections),
        "invariant": dict(model.invariants),
    }
    return table[record_type].get(key)


def _refs(invariant: Invariant) -> frozenset[str]:
    return invariant.from_refs | invariant.to_refs | invariant.within | invariant.unless_through


def _shown(interval: Interval) -> str:
    if interval.is_top:
        return "anything"
    if interval.exact is not None:
        return interval.exact
    parts = [
        f"at least {interval.must}" if interval.must else "",
        f"at most {interval.may}" if interval.may else "",
    ]
    return ", ".join(p for p in parts if p)


class _Checker:
    def __init__(self, project: LoadResult, registry: Registry) -> None:
        self.project = project
        self.registry = registry
        self.engine = TypeEngine(registry)
        self.element_kinds: NameSets = registry.kind_domain("element")
        self.connection_kinds: NameSets = registry.kind_domain("connection")
        self.findings: list[Finding] = []
        self.spaces = [
            _Space(project.model, project.locate, PROJECT, definite_only=False),
            *(
                _Space(context.model, context.locate, owner, definite_only=True)
                for owner, context in sorted(registry.templates.items())
            ),
        ]

    def _add(
        self, space: _Space, code: str, severity: Severity, message: str, where: Location
    ) -> None:
        if space.definite_only and severity is not Severity.ERROR:
            return
        self.findings.append(Finding(code, severity, message, where))

    def _where(self, space: _Space, record_type: str, key: str, field: str) -> Location:
        return replace(space.locate(record_type, key), field=field)

    # ---- resolving references

    def _resolve(self, reference: str) -> tuple[TemplateContext, str, TemplateRecord] | str | None:
        """The template record a reference names, a reason it names none, or None when it
        can't be known (its pack isn't available)."""
        owner, _, key = reference.partition(":")
        context = self.registry.templates.get(owner)
        if context is None:
            if owner in self.registry.unavailable:
                return None
            return f"template {reference} is unknown: no pack {owner!r} is listed in `[packs]`"
        record_type = RECORD_TYPES[["E", "P", "C", "I"].index(key[0])]
        record = _lookup(context.model, record_type, key)
        if record is None:
            whose = (
                "the project's templates define" if owner == PROJECT else f"pack {owner} defines"
            )
            return f"{whose} no {record_type} {key}"
        return context, record_type, record

    def _roots(self, model: Model, record_type: str, record: TemplateRecord) -> frozenset[str]:
        """The template roots a record belongs to: its elements' top-level ancestors."""
        match record:
            case Element():
                owners = {record.id}
            case Port():
                owners = {record.element}
            case Connection():
                ports = (model.ports.get(record.from_port), model.ports.get(record.to_port))
                owners = {p.element for p in ports if p is not None}
            case Invariant():
                owners = {
                    ref if ref.startswith("E-") else model.ports[ref].element
                    for ref in _refs(record)
                    if ref in model.elements or ref in model.ports
                }
        found: set[str] = set()
        for owner in owners:
            for candidate in (owner, *model.ancestors(owner)):
                element = model.elements.get(candidate)
                if element is not None and not element.parents:
                    found.add(candidate)
        return frozenset(found)

    def _describe(self, context: TemplateContext, record_type: str, key: str) -> str:
        record = _lookup(context.model, record_type, key)
        name = getattr(record, "name", None)
        reference = f"{context.owner}:{key}"
        return f"{record_type} {name} ({reference})" if name else f"{record_type} {reference}"

    # ---- the checks

    def run(self) -> list[Finding]:
        for space in self.spaces:
            self._mapping(space)
            self._flows(space)
        self._cycles()
        return self.findings

    def _mapping(self, space: _Space) -> None:
        images: defaultdict[tuple[str, str], list[tuple[str, TemplateRecord]]] = defaultdict(list)
        instances: list[tuple[Element, TemplateContext, str]] = []
        for record_type, record in _records(space.model):
            for entry in sorted(record.templates, key=lambda e: (e.of, e.root or "")):
                where = self._where(space, record_type, record.id, "templates")
                found = self._resolve(entry.of)
                if found is None:
                    continue
                if isinstance(found, str):
                    self._add(space, "D7", Severity.ERROR, found, where)
                    continue
                context, _, template = found
                is_root = isinstance(template, Element) and not template.parents
                if entry.root is None:
                    if is_root and isinstance(record, Element):
                        instances.append((record, context, template.id))
                    else:
                        self._add(
                            space,
                            "M1",
                            Severity.ERROR,
                            f"follows {entry.of}, a part of a template, so its entry names "
                            "its instance's `root`",
                            where,
                        )
                    continue
                if is_root:
                    self._add(
                        space,
                        "M1",
                        Severity.ERROR,
                        f"follows the template root {entry.of}, so it is an instance root: its "
                        "entry names no `root`",
                        where,
                    )
                    continue
                root = space.model.elements.get(entry.root)
                if root is None:
                    continue  # a broken reference, reported when loading
                roots = self._roots(context.model, record_type, template)
                if not any(TemplateEntry(f"{context.owner}:{r}") in root.templates for r in roots):
                    self._add(
                        space,
                        "M1",
                        Severity.ERROR,
                        f"names {entry.root} as the root of its instance of {entry.of}, but "
                        f"{entry.root} is no instance of that template",
                        where,
                    )
                    continue
                images[entry.root, entry.of].append((record_type, record))
        for root, context, template_root in instances:
            self._instance(space, root, context, template_root, images)

    def _instance(
        self,
        space: _Space,
        root: Element,
        context: TemplateContext,
        template_root: str,
        images: dict[tuple[str, str], list[tuple[str, TemplateRecord]]],
    ) -> None:
        """One instance: an image of each template record, in its place, conforming."""
        tm = context.model
        elements = {template_root, *tm.descendants(template_root)}
        ports = {p for e in elements for p in tm.ports_of(e)}
        parts: list[tuple[str, str]] = [("element", e) for e in sorted(elements - {template_root})]
        parts += [("port", p) for p in sorted(ports)]
        parts += [
            ("connection", c.id)
            for c in sorted(tm.connections.values(), key=lambda c: c.id)
            if c.from_port in ports and c.to_port in ports
        ]
        parts += [
            ("invariant", i.id)
            for i in sorted(tm.invariants.values(), key=lambda i: i.id)
            if _refs(i) <= elements | ports
        ]
        mapped: dict[str, str] = {template_root: root.id}
        placed: list[tuple[str, TemplateRecord, TemplateRecord]] = []
        missing: list[str] = []
        for record_type, key in parts:
            found = images.get((root.id, f"{context.owner}:{key}"), [])
            template = _lookup(tm, record_type, key)
            assert template is not None
            if not found:
                missing.append(self._describe(context, record_type, key))
                continue
            if len(found) > 1:
                first = found[0][1].id
                for _, other in found[1:]:
                    self._add(
                        space,
                        "M1",
                        Severity.ERROR,
                        f"is a second image of {self._describe(context, record_type, key)} in "
                        f"instance {root.id}, after {first}",
                        self._where(space, record_type, other.id, "templates"),
                    )
                continue
            mapped[key] = found[0][1].id
            placed.append((record_type, template, found[0][1]))
        if missing:
            self._add(
                space,
                "M2",
                Severity.WARNING,
                f"instance of {self._describe(context, 'element', template_root)} is incomplete:"
                f" no image of {', '.join(missing)}",
                self._where(space, "element", root.id, "templates"),
            )
        for record_type, template, image in placed:
            where = self._where(space, record_type, image.id, "templates")
            described = self._describe(context, record_type, template.id)
            self._placement(space, context, template, image, mapped, described, where)
            self._conformance(space, context, template, image, mapped, described, root.id)

    def _placement(
        self,
        space: _Space,
        context: TemplateContext,
        template: TemplateRecord,
        image: TemplateRecord,
        mapped: dict[str, str],
        described: str,
        where: Location,
    ) -> None:
        """M1: an image in its template's place (ADR 0017 §2)."""
        problems: list[str] = []
        match template, image:
            case Element(), Element():
                parents = [p for p in template.parents if p in context.model.elements]
                wanted = {mapped[p] for p in parents if p in mapped}
                if len(wanted) == len(parents) and not wanted & image.parents:
                    inside = ", ".join(sorted(wanted))
                    problems.append(f"isn't inside {inside}, the image of its template's parent")
            case Port(), Port():
                owner = mapped.get(template.element)
                if owner is not None and image.element != owner:
                    problems.append(
                        f"belongs to {image.element}, not to {owner}, the image of its "
                        "template's element"
                    )
                if image.direction != template.direction:
                    problems.append(f"{image.direction}, where its template {template.direction}")
            case Connection(), Connection():
                for end, ours, theirs in (
                    ("from", image.from_port, template.from_port),
                    ("to", image.to_port, template.to_port),
                ):
                    wanted_port = mapped.get(theirs)
                    if wanted_port is not None and ours != wanted_port:
                        problems.append(
                            f"runs {end} {ours}, not {wanted_port}, the image of its "
                            "template's port"
                        )
            case _:
                pass
        for problem in problems:
            self._add(space, "M1", Severity.ERROR, f"as the image of {described}, {problem}", where)

    # ---- conformance (ADR 0017 §3–§6)

    def _conformance(
        self,
        space: _Space,
        context: TemplateContext,
        template: TemplateRecord,
        image: TemplateRecord,
        mapped: dict[str, str],
        described: str,
        root: str,
    ) -> None:
        match template, image:
            case Element(), Element():
                self._kinds(
                    space,
                    self.element_kinds,
                    template.kinds,
                    image.kinds,
                    described,
                    space.locate("element", image.id),
                )
            case Port(), Port():
                where = space.locate("port", image.id)
                self._kinds(
                    space, self.connection_kinds, template.kinds, image.kinds, described, where
                )
                self._types(space, context, template.type, image.type, described, where)
                self._affected(space, context, template, image, mapped, described, root)
            case Connection(), Connection():
                where = space.locate("connection", image.id)
                self._kinds(
                    space, self.connection_kinds, template.kinds, image.kinds, described, where
                )
                self._types(space, context, template.type, image.type, described, where)
            case Invariant(), Invariant():
                self._strength(space, template, image, mapped, described)
            case _:
                pass

    def _severity(self, verdict_answer: Answer, *open_: bool) -> Severity:
        if verdict_answer is Answer.NO:
            return Severity.ERROR
        return Severity.INFO if any(open_) else Severity.WARNING

    def _kinds(
        self,
        space: _Space,
        domain: NameSets,
        template: NameSet,
        image: NameSet,
        described: str,
        where: Location,
    ) -> None:
        """G5: the image's kinds lie within its template's."""
        fit = domain.within(image.must, image.may, template.must, template.may)
        if fit.answer is Answer.YES:
            return
        where = replace(where, field="kinds")
        if fit.answer is Answer.NO:
            message = (
                f"is of kind {fit.outside[0]!r}, which {described} doesn't allow"
                if fit.outside
                else f"lacks kind {fit.missing[0]!r}, which {described} requires"
            )
        elif image.may is None and template.may is not None:
            message = f"may not lie within the kinds of {described}: its kinds aren't known"
        elif fit.outside:
            message = (
                f"may not lie within the kinds of {described}: it may be of kind "
                f"{', '.join(map(repr, fit.outside))}"
            )
        else:
            message = (
                f"may not lie within the kinds of {described}: it may lack kind "
                f"{', '.join(map(repr, fit.missing))}"
            )
        severity = self._severity(fit.answer, image.basis == "open", template.basis == "open")
        self._add(space, "G5", severity, message, where)

    def _bounds(self, interval: Interval, owner: str) -> Bounds[TypeExpr]:
        return bounds_from_interval(interval, lambda text: parse_type(text, owner), self.engine)

    def _types(
        self,
        space: _Space,
        context: TemplateContext,
        template: Interval,
        image: Interval,
        described: str,
        where: Location,
    ) -> None:
        """G6: the image's type lies within its template's."""
        if template.is_top:
            return
        verdict: Verdict = contained(
            self.engine, self._bounds(image, space.owner), self._bounds(template, context.owner)
        )
        if verdict.yes:
            return
        if verdict.no:
            message = (
                f"has a type that can't lie within that of {described} ({_shown(template)}): "
                "no type is in both"
            )
        else:
            message = f"may have a type outside that of {described} ({_shown(template)})"
        severity = self._severity(verdict.answer, image.basis == "open", template.basis == "open")
        self._add(space, "G6", severity, message, replace(where, field="type"))

    def _affected(
        self,
        space: _Space,
        context: TemplateContext,
        template: Port,
        image: Port,
        mapped: dict[str, str],
        described: str,
        root: str,
    ) -> None:
        """G7: what affects the image's output lies within what may affect its template's,
        the template's `unmodelled` admitting inputs that image nothing here (ADR 0017 §5).

        In the model, a written list is exact (ADR 0018): an input it names that the template
        doesn't allow is definite, an error. An absent list may name more: a warning. In a
        template context lists are upper bounds, so nothing there is definite."""
        if template.direction != "produces" or image.direction != "produces":
            return
        images_here = set(mapped.values())
        inputs = {
            p
            for p in space.model.boundary(image.element)
            if space.model.ports[p].direction == "consumes"
        }
        for kind in sorted(template.affected_by):
            allowed_template = context.model.affects(template.element, kind).get(template.id)
            actual = space.model.affects_bounds(image.element, kind).get(image.id)
            if allowed_template is None or actual is None:
                continue
            allowed = {mapped[i] for i in allowed_template if i in mapped}
            if UNMODELLED in allowed_template:
                allowed |= {UNMODELLED} | {i for i in inputs if i not in images_here}
            definite: set[str] = set() if space.definite_only else set(actual.definite - allowed)
            possible = actual.possible - allowed - definite
            where = self._where(space, "port", image.id, f"affected_by.{kind}")
            if definite:
                self._add(
                    space,
                    "G7",
                    Severity.ERROR,
                    f"is affected along kind {kind!r} by {', '.join(sorted(definite))}, which "
                    f"{described} doesn't allow (instance {root})",
                    where,
                )
            elif possible:
                self._add(
                    space,
                    "G7",
                    Severity.WARNING,
                    f"may be affected along kind {kind!r} by {', '.join(sorted(possible))}, "
                    f"which {described} doesn't allow (instance {root})",
                    where,
                )

    def _strength(
        self,
        space: _Space,
        template: Invariant,
        image: Invariant,
        mapped: dict[str, str],
        described: str,
    ) -> None:
        """G8: an invariant's copy is at least as strong as its template (ADR 0017 §6)."""
        where = space.locate("invariant", image.id)
        if image.shape != template.shape:
            self._add(
                space,
                "G8",
                Severity.ERROR,
                f"is a {image.shape} invariant, where {described} is {template.shape}",
                replace(where, field="shape"),
            )
            return
        broader = self.registry.is_kind(template.kind, image.kind, "connection")
        if not broader.yes:
            self._add(
                space,
                "G8",
                Severity.ERROR if broader.no else Severity.WARNING,
                f"covers kind {image.kind!r}, which {'is not' if broader.no else 'may not be'} "
                f"{described}'s kind {template.kind!r} or broader",
                replace(where, field="kind"),
            )
        for field, ours, theirs, larger in (
            ("from", image.from_refs, template.from_refs, True),
            ("to", image.to_refs, template.to_refs, True),
            ("within", image.within, template.within, True),
            ("unless_through", image.unless_through, template.unless_through, False),
        ):
            images = {mapped[r] for r in theirs if r in mapped}
            weaker = sorted(images - ours) if larger else sorted(ours - images)
            if weaker:
                what = "lacks" if larger else "adds"
                self._add(
                    space,
                    "G8",
                    Severity.ERROR,
                    f"is weaker than {described}: its `{field}` {what} {', '.join(weaker)}",
                    replace(where, field=field),
                )

    # ---- flows (types.md §4)

    def _flows(self, space: _Space) -> None:
        """G9: a connection's type against its producing and consuming ports' types."""
        model = space.model
        for connection in sorted(model.connections.values(), key=lambda c: c.id):
            source = model.ports.get(connection.from_port)
            target = model.ports.get(connection.to_port)
            if source is None or target is None:
                continue
            where = self._where(space, "connection", connection.id, "type")
            produced = self._bounds(source.type, space.owner)
            accepted = self._bounds(target.type, space.owner)
            opened = [i.basis == "open" for i in (connection.type, source.type, target.type)]
            if connection.type.is_top:
                # Nothing declared: it carries at most what the producing port may produce,
                # and what its template connections allow (types.md §1).
                may = produced.may
                for template in self._template_connections(connection):
                    context, record = template
                    bound = self._bounds(record.type, context.owner).may
                    may = self.engine.meet(may, bound)
                carried = Bounds(self.engine.bottom(), may)
                derived = " (derived from the producing port and any template)"
            else:
                carried = self._bounds(connection.type, space.owner)
                derived = ""
                self._flow(space, carried, produced, "produces", source, where, opened, "")
            self._flow(space, carried, accepted, "accepts", target, where, opened, derived)

    def _template_connections(
        self, connection: Connection
    ) -> list[tuple[TemplateContext, Connection]]:
        found: list[tuple[TemplateContext, Connection]] = []
        for entry in sorted(connection.templates, key=lambda e: e.of):
            resolved = self._resolve(entry.of)
            if resolved is not None and not isinstance(resolved, str):
                context, _, record = resolved
                if isinstance(record, Connection):
                    found.append((context, record))
        return found

    def _flow(
        self,
        space: _Space,
        carried: Bounds[TypeExpr],
        port: Bounds[TypeExpr],
        verb: str,
        record: Port,
        where: Location,
        opened: list[bool],
        derived: str,
    ) -> None:
        graded = grade_flow(self.engine, carried, port)
        name = space.model.port_path(record.id) or record.id
        shown = graded.witness not in (None, "any")  # `any` names no value worth showing
        example = f" (for example {graded.witness})" if shown else ""
        match graded.grade:
            case Grade.SAFE:
                return
            case Grade.IMPOSSIBLE:
                severity, message = Severity.ERROR, f"carries nothing port {name} {verb}"
            case Grade.KNOWN:
                severity = Severity.WARNING
                message = f"carries values port {name} doesn't {verb[:-1]}{example}"
            case Grade.POSSIBLE:
                severity = Severity.INFO if any(opened) else Severity.WARNING
                message = f"may carry values port {name} doesn't {verb[:-1]}{example}"
        self._add(space, "G9", severity, message + derived, where)

    # ---- cycles (ADR 0017 §1)

    def _cycles(self) -> None:
        """M3: a template that follows itself, directly or through other templates."""
        edges: defaultdict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
        first: dict[tuple[tuple[str, str], tuple[str, str]], tuple[_Space, str, str]] = {}
        for space in self.spaces:
            if not space.definite_only:
                continue  # the model's records are never parts of templates
            for record_type, record in _records(space.model):
                sources = {(space.owner, r) for r in self._roots(space.model, record_type, record)}
                for entry in sorted(record.templates, key=lambda e: e.of):
                    found = self._resolve(entry.of)
                    if found is None or isinstance(found, str):
                        continue
                    context, target_type, template = found
                    targets = {
                        (context.owner, r)
                        for r in self._roots(context.model, target_type, template)
                    }
                    for source in sources:
                        for target in targets:
                            edges[source].add(target)
                            first.setdefault((source, target), (space, record_type, record.id))
        reported: set[tuple[str, str]] = set()
        for node in sorted(edges):
            if node in reported:
                continue
            path = self._path_back(node, edges)
            if path is None:
                continue
            reported.update(path)
            space, record_type, key = first[path[0], path[1] if len(path) > 1 else path[0]]
            shown = " → ".join(f"{o}:{r}" for o, r in (*path, path[0]))
            self._add(
                space,
                "M3",
                Severity.ERROR,
                f"template cycle {shown}: a template can't follow itself",
                self._where(space, record_type, key, "templates"),
            )

    @staticmethod
    def _path_back(
        start: tuple[str, str], edges: dict[tuple[str, str], set[tuple[str, str]]]
    ) -> list[tuple[str, str]] | None:
        """A shortest path from `start` back to itself, or None."""
        routes: dict[tuple[str, str], list[tuple[str, str]]] = {start: [start]}
        layer = [start]
        while layer:
            following: list[tuple[str, str]] = []
            for node in layer:
                for target in sorted(edges.get(node, ())):
                    if target == start:
                        return routes[node]
                    if target not in routes:
                        routes[target] = [*routes[node], target]
                        following.append(target)
            layer = following
        return None
