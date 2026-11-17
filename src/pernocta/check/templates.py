"""Template checks (slice 1 step 4e; ADR 0017 §2–§6): the mapping, conformance, and flows.

| Code | Finding |
|---|---|
| D7 | (also) a template or template record nothing defines |
| M1 | A broken mapping (error): an entry whose record isn't part of its instance's |
|    | template, an image in the wrong place, or two images of one template record in one |
|    | instance |
| M2 | An incomplete instance: template records with no image (warning) |
| M3 | A template that follows itself, directly or through other templates (error) |
| G5 | An image's kinds outside its template's |
| G6 | An image's type outside its template's |
| G7 | An image's output affected by more than its template's allows: an error for a |
|    | written list, which is exact (ADR 0018), a warning for an absent one |
| G8 | An invariant's copy weaker than its template |
| G9 | A connection's type against its producing and consuming ports' types |

Every record that follows a template names, in its own `templates` entry, the template
record it is an image of and its instance, a `T-` record naming the template (ADR 0026 §2).
So the mapping is checked entry by entry: grouped by instance and template record, counted,
placed, and compared. Nothing is inferred.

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
from pernocta.model.names import selected_kind
from pernocta.model.records import (
    Connection,
    Element,
    Instance,
    Interval,
    Invariant,
    NameSet,
    Port,
)
from pernocta.problems import Finding, Location, Severity
from pernocta.registry import Registry
from pernocta.registry.registry import TemplateContext, TemplateRecord
from pernocta.sets.bounds import Bounds, Grade, bounds_from_interval, contained, grade_flow
from pernocta.sets.logic import Answer, Verdict
from pernocta.sets.names import NameSets
from pernocta.store import LoadResult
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

    def _template(self, reference: str) -> tuple[TemplateContext, str] | str | None:
        """The template `<owner>:<name>` names, a reason it names none, or None when it can't
        be known (its pack isn't available)."""
        owner, _, name = reference.partition(":")
        context = self.registry.templates.get(owner)
        if context is None:
            if owner in self.registry.unavailable:
                return None
            return f"template {reference} is unknown: no pack {owner!r} is listed in `[packs]`"
        if name not in context.model.templates():
            whose = "the project's templates have" if owner == PROJECT else f"pack {owner} has"
            return f"{whose} no template {name}"
        return context, name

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
        templates: dict[str, tuple[TemplateContext, str]] = {}
        for key in sorted(space.model.instances):
            instance = space.model.instances[key]
            found = self._template(instance.template)
            if isinstance(found, str):
                where = self._where(space, "instance", key, "template")
                self._add(space, "D7", Severity.ERROR, found, where)
            elif found is not None:
                templates[key] = found
        for record_type, record in _records(space.model):
            for entry in sorted(record.templates, key=lambda e: (e.of, e.instance)):
                where = self._where(space, record_type, record.id, "templates")
                found = self._resolve(entry.of)
                if found is None:
                    continue
                if isinstance(found, str):
                    self._add(space, "D7", Severity.ERROR, found, where)
                    continue
                if entry.instance not in templates:
                    continue  # a missing instance (D7) or an unknown template, reported above
                context, _, template = found
                wanted, name = templates[entry.instance]
                part_of = context.model.template_name(template)
                if context.owner != wanted.owner or part_of != name:
                    self._add(
                        space,
                        "M1",
                        Severity.ERROR,
                        f"follows {entry.of}, which is part of template "
                        f"{context.owner}:{part_of}, but its instance {entry.instance} follows "
                        f"{wanted.owner}:{name}",
                        where,
                    )
                    continue
                images[entry.instance, entry.of].append((record_type, record))
        for key, (context, name) in sorted(templates.items()):
            self._instance(space, space.model.instances[key], context, name, images)

    def _instance(
        self,
        space: _Space,
        instance: Instance,
        context: TemplateContext,
        name: str,
        images: dict[tuple[str, str], list[tuple[str, TemplateRecord]]],
    ) -> None:
        """One instance: an image of each template record, in its place, conforming."""
        tm = context.model
        parts = [
            (record_type, record.id)
            for record_type, record in _records(tm)
            if tm.template_name(record) == name
        ]
        mapped: dict[str, str] = {}
        placed: list[tuple[str, TemplateRecord, TemplateRecord]] = []
        missing: list[str] = []
        for record_type, key in parts:
            found = images.get((instance.id, f"{context.owner}:{key}"), [])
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
                        f"instance {instance.id}, after {first}",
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
                f"instance of template {instance.template} is incomplete: no image of "
                f"{', '.join(missing)}",
                self._where(space, "instance", instance.id, "template"),
            )
        for record_type, template, image in placed:
            where = self._where(space, record_type, image.id, "templates")
            described = self._describe(context, record_type, template.id)
            self._placement(space, context, template, image, mapped, described, where)
            self._conformance(space, context, template, image, mapped, described, instance.id)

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
                wanted = None if template.parent is None else mapped.get(template.parent)
                if wanted is not None and image.parent != wanted:
                    problems.append(f"isn't inside {wanted}, the image of its template's parent")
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
        instance: str,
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
                self._affected(space, context, template, image, mapped, described, instance)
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
        instance: str,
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
                    f"{described} doesn't allow (instance {instance})",
                    where,
                )
            elif possible:
                self._add(
                    space,
                    "G7",
                    Severity.WARNING,
                    f"may be affected along kind {kind!r} by {', '.join(sorted(possible))}, "
                    f"which {described} doesn't allow (instance {instance})",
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
            images = {
                r if selected_kind(r) else mapped[r]
                for r in theirs
                if selected_kind(r) or r in mapped
            }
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
                source_name = space.model.template_name(record)
                if source_name is None:
                    continue
                source = (space.owner, source_name)
                for entry in sorted(record.templates, key=lambda e: e.of):
                    found = self._resolve(entry.of)
                    if found is None or isinstance(found, str):
                        continue
                    context, _, template = found
                    target_name = context.model.template_name(template)
                    if target_name is None:
                        continue
                    target = (context.owner, target_name)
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
