"""Assembling the registry, and checking how names are used (ADR 0014 §8, §9).

| Code | Finding |
|---|---|
| D7 | A name nothing defines (broken reference) |
| K2 | A pack listed or required but not available; what it would provide is unknown |
| K3 | A name from a pack its user doesn't declare: in `[packs]` (project: error), or in |
|    | `requires` (pack: warning) |
| K4 | A cycle: kinds refining each other, or types defined through each other |
| K5 | A name of the wrong category, such as a kind refining a type |
| K6 | A domain used for a capability it doesn't declare |
| K14 | A kind inheriting different defaults for one attribute, without its own (ADR 0015 §8) |
| K13 | A pack listed in `[packs]` whose names the project doesn't use (info) |

Packs' namespaces don't overlap (§3), so assembly never has to choose between two
definitions, and the result doesn't depend on the order packs are given in.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from pernocta.model.model import Model
from pernocta.model.names import owner_of, selected_kind
from pernocta.model.records import AttrValue, DomainDef, Interval, Kind, NameSet, TypeDef
from pernocta.problems import Finding, Location, Severity, finding_order
from pernocta.registry.registry import Entry, Origin, Registry, TemplateContext, Use
from pernocta.sets.domain import Domain
from pernocta.store.packs import Pack
from pernocta.store.store import LoadResult
from pernocta.types.ast import (
    DomainRef,
    DomainValue,
    Exactly,
    Intersection,
    Named,
    Star,
    TypeExpr,
    Union,
    render,
)
from pernocta.types.parser import parse_type
from pernocta.vocabulary import ANY_TYPE, CORE_NAMES, KIND_SORTS, PROJECT, KindSort

# "kind" is either sort: a kind that applies to both names its parents as kinds of either.
Category = Literal["element kind", "connection kind", "kind", "type", "domain"]
CATEGORIES: tuple[Category, ...] = ("element kind", "connection kind", "type", "domain")
SORT_CATEGORY: Mapping[KindSort, Category] = {
    "element": "element kind",
    "connection": "connection kind",
}
CONFIG = Path("pernocta.toml")


@dataclass(frozen=True)
class RegistryResult:
    registry: Registry
    findings: tuple[Finding, ...]


def assemble(
    project: LoadResult,
    packs: Sequence[Pack],
    explained: frozenset[str] = frozenset(),
    installed: frozenset[str] = frozenset(),
    implementations: Mapping[str, Domain[Any]] | None = None,
) -> RegistryResult:
    """The registry for a loaded project and the packs resolved for it.

    Every pack listed in `[packs]` or required by a given pack should be among `packs`;
    those that aren't are reported (K2), and their names are unknown. Packs in `explained`
    are missing for a reason already reported (resolution, the lock), so they get no K2.
    `installed` lets an unknown name hint at an installed pack that isn't listed.
    `implementations` are the domains pack code provides (`registry.code`).
    """
    by_id: dict[str, Pack] = {}
    for pack in packs:
        if pack.manifest.id in by_id:
            raise ValueError(f"pack {pack.manifest.id!r} given twice")
        by_id[pack.manifest.id] = pack
    findings, unavailable = _unavailable(project, by_id, explained)
    registry = _registry(project, by_id, unavailable, implementations or {})
    checker = _Checker(registry, by_id, frozenset(project.config.packs), installed)
    checker.definitions()
    checker.model(project)
    findings += checker.findings
    findings += _unused(project, checker.used)
    findings += _cycles(registry)
    ordered = sorted(dict.fromkeys(findings), key=finding_order)
    uses = {name: tuple(dict.fromkeys(found)) for name, found in sorted(checker.uses.items())}
    return RegistryResult(replace(registry, uses=uses), tuple(ordered))


def _unavailable(
    project: LoadResult, packs: Mapping[str, Pack], explained: frozenset[str]
) -> tuple[list[Finding], set[str]]:
    findings: list[Finding] = []
    unavailable: set[str] = set(explained)
    for pack_id in sorted(project.config.packs):
        if pack_id not in packs and pack_id not in explained:
            unavailable.add(pack_id)
            findings.append(
                Finding(
                    "K2",
                    Severity.ERROR,
                    f"pack {pack_id!r} is listed but not available; everything it provides "
                    "is unknown",
                    Location(file=CONFIG, field=f"packs.{pack_id}"),
                )
            )
    for pack_id, pack in sorted(packs.items()):
        for required in sorted(pack.manifest.requires):
            if required not in packs and required not in explained:
                unavailable.add(required)
                findings.append(
                    Finding(
                        "K2",
                        Severity.ERROR,
                        f"pack {pack_id!r} requires {required!r}, which is not available; "
                        "everything it provides is unknown",
                        Location(file=pack.display / "pack.toml", field=f"requires.{required}"),
                    )
                )
    return findings, unavailable


def _registry(
    project: LoadResult,
    packs: Mapping[str, Pack],
    unavailable: set[str],
    implementations: Mapping[str, Domain[Any]],
) -> Registry:
    kinds: dict[str, Entry[Kind]] = {}
    types: dict[str, Entry[TypeDef]] = {}
    domains: dict[str, Entry[DomainDef]] = {}
    roots = {PROJECT: project.config.root}
    for pack_id, pack in sorted(packs.items()):
        roots[pack_id] = pack.root

        def origin(record_type: str, name: str, pack: Pack = pack) -> Origin:
            location = pack.locations[record_type, name]
            return Origin(pack.manifest.id, pack.manifest.version, location)

        kinds |= {name: Entry(r, origin("kind", name)) for name, r in pack.kinds.items()}
        types |= {name: Entry(r, origin("type", name)) for name, r in pack.types.items()}
        domains |= {name: Entry(r, origin("domain", name)) for name, r in pack.domains.items()}

    def project_origin(record_type: str, name: str) -> Origin:
        return Origin(PROJECT, None, project.locate(record_type, name))

    model = project.model
    kinds |= {name: Entry(r, project_origin("kind", name)) for name, r in model.kinds.items()}
    types |= {name: Entry(r, project_origin("type", name)) for name, r in model.types.items()}
    templates = {
        pack_id: TemplateContext(pack_id, pack.templates, pack.template_locations)
        for pack_id, pack in sorted(packs.items())
    }
    templates[PROJECT] = TemplateContext(PROJECT, project.templates, project.template_locations)
    return Registry(
        kinds=dict(sorted(kinds.items())),
        types=dict(sorted(types.items())),
        domains=dict(sorted(domains.items())),
        roots=roots,
        unavailable=frozenset(unavailable),
        implementations=dict(sorted(implementations.items())),
        templates=templates,
    )


@dataclass(frozen=True)
class _User:
    """Whoever uses a name: the project, or a pack."""

    owner: str  # `custom` or a pack ID
    declared: frozenset[str]  # the packs whose names it may use

    @property
    def is_project(self) -> bool:
        return self.owner == PROJECT


class _Checker:
    def __init__(
        self,
        registry: Registry,
        packs: Mapping[str, Pack],
        listed: frozenset[str],
        installed: frozenset[str],
    ) -> None:
        self.registry = registry
        self.packs = packs
        self.listed = listed
        self.installed = installed
        self.findings: list[Finding] = []
        self.used: set[str] = set()  # owners of the names the project uses
        self.uses: defaultdict[str, list[Use]] = defaultdict(list)

    def _add(self, code: str, severity: Severity, message: str, where: Location) -> None:
        self.findings.append(Finding(code, severity, message, where))

    def _user(self, owner: str | None) -> _User:
        if owner is None or owner == PROJECT:
            return _User(PROJECT, self.listed)
        return _User(owner, frozenset(self.packs[owner].manifest.requires))

    # ---- one reference

    def _defined(self, category: Category, name: str) -> bool:
        match category:
            case "element kind":
                return self.registry.has_kind(name, "element")
            case "connection kind":
                return self.registry.has_kind(name, "connection")
            case "kind":
                return any(self.registry.has_kind(name, sort) for sort in KIND_SORTS)
            case "type":
                return name in self.registry.types
            case "domain":
                return name in self.registry.domains

    def name(self, name: str, category: Category, where: Location, user: _User) -> bool:
        """Check one reference. True if it names something of `category`."""
        self.uses[name].append(Use(where, user.owner))
        if user.is_project:
            self.used.add(owner_of(name))
        if self._defined(category, name):
            self._declared(name, where, user)
            return True
        for other in CATEGORIES:
            if other != category and self._defined(other, name):
                message = f"{name!r} is {_a(other)}, not {_a(category)}"
                self._add("K5", Severity.ERROR, message, where)
                return False
        if self.registry.is_unavailable(name):
            self._declared(name, where, user)  # unknown, and covered by its pack's K2
            return False
        self._add("D7", Severity.ERROR, self._unknown(name, category, user), where)
        return False

    def _declared(self, name: str, where: Location, user: _User) -> None:
        """K3: a name from a pack the user hasn't listed or required."""
        owner = owner_of(name)
        if owner == user.owner or owner in user.declared or owner in CORE_NAMES:
            return
        if owner == PROJECT:
            message = f"{name!r} is the project's: packs can't use the project's names"
            self._add("K3", Severity.WARNING, message, where)
        elif user.is_project:
            message = (
                f"{name!r} comes from pack {owner!r}, which `[packs]` doesn't list: it is "
                "here only as another pack's dependency"
            )
            self._add("K3", Severity.ERROR, message, where)
        else:
            message = f"{name!r} comes from pack {owner!r}, which {user.owner!r} doesn't require"
            self._add("K3", Severity.WARNING, message, where)

    def _unknown(self, name: str, category: Category, user: _User) -> str:
        owner = owner_of(name)
        if owner == user.owner == PROJECT:
            return f"no {category} {name!r} is defined in this project"
        if owner == user.owner or owner in self.packs:
            pack = self.packs[owner].manifest
            return f"pack {owner} {pack.version} defines no {category} {name!r}"
        if owner in CORE_NAMES:
            return f"the core defines no {category} {name!r}"
        if owner == PROJECT:
            return f"{name!r} is the project's: packs can't use the project's names"
        if user.is_project and owner in self.installed:
            return (
                f"{category} {name!r} is unknown: pack {owner!r} is installed but not listed "
                "in `[packs]`"
            )
        if user.is_project:
            return f"{category} {name!r} is unknown: no pack {owner!r} is listed in `[packs]`"
        return f"{category} {name!r} is unknown: {user.owner!r} doesn't require a pack {owner!r}"

    def capability(
        self, domain: str, capability: str, purpose: str, where: Location, user: _User
    ) -> None:
        if not self.name(domain, "domain", where, user):
            return
        declared = self.registry.domains[domain].record.capabilities
        # A version scheme's values are ranges, a set algebra the core supplies.
        implied = declared | {"set"} if "version_scheme" in declared else declared
        if capability not in implied:
            self._add(
                "K6",
                Severity.ERROR,
                f"domain {domain!r} doesn't declare the {capability!r} capability needed for "
                f"{purpose}",
                where,
            )

    def type_expr(self, text: str, where: Location, user: _User) -> None:
        for atom in _atoms(parse_type(text, user.owner)):
            match atom:
                case Named(name):
                    self.name(name, "type", where, user)
                case DomainValue(domain):
                    self.capability(domain, "set", "values in types", where, user)
                case DomainRef(domain):
                    self.capability(domain, "type_source", "type references", where, user)

    # ---- what to check

    def definitions(self) -> None:
        registry = self.registry
        for entry in registry.kinds.values():
            kind, where, user = entry.record, entry.origin.location, self._user(entry.origin.owner)
            for field, names in (("refines", kind.refines), ("includes", kind.includes)):
                for name in sorted(names):
                    self.kind_name(name, kind.sorts, replace(where, field=field), user)
            for key, declaration in sorted(kind.attrs.items()):
                self.type_expr(declaration.type, replace(where, field=f"attrs.{key}"), user)
            self._default_conflicts(kind, where)
        for entry in registry.types.values():
            named, where, user = entry.record, entry.origin.location, self._user(entry.origin.owner)
            for parent in sorted(named.refines - {ANY_TYPE}):
                self.name(parent, "type", replace(where, field="refines"), user)
            if named.definition is not None:
                self.type_expr(named.definition, replace(where, field="definition"), user)

    def model(self, project: LoadResult) -> None:
        user = self._user(PROJECT)
        self.records(project.model, project.locate, user)
        self.records(project.templates, project.locate_template, user)
        for pack_id, pack in sorted(self.packs.items()):
            context = self.registry.templates[pack_id]
            self.records(pack.templates, context.locate, self._user(pack_id))
        for kind, required in sorted(project.config.kind_conventions.items()):
            at = Location(file=CONFIG, field=f"conventions.kinds.{kind}")
            for name in sorted({kind, *required}):
                self.name(name, "connection kind", at, user)

    def records(self, model: Model, locate: Callable[[str, str], Location], user: _User) -> None:
        """The names a model or a template context uses."""
        for element in sorted(model.elements.values(), key=lambda e: e.id):
            where = locate("element", element.id)
            for kind in sorted(_named(element.kinds)):
                self.name(kind, "element kind", replace(where, field="kinds"), user)
            if element.language is not None:
                # A language is what a language pack provides: a domain its code binds to.
                self.capability(
                    element.language,
                    "binding",
                    "an element's language",
                    replace(where, field="language"),
                    user,
                )
            for field, interval in (
                ("language_version", element.language_version),
                ("version", element.version),
            ):
                for bound in _bounds(interval):
                    scheme = bound.split(":", 1)[0]
                    self.capability(
                        scheme, "version_scheme", "versions", replace(where, field=field), user
                    )
            for binding in sorted(element.binds):
                scheme = binding.split(":", 1)[0]
                if scheme != "path":
                    self.capability(
                        scheme, "binding", "bindings", replace(where, field="binds"), user
                    )
        for port in sorted(model.ports.values(), key=lambda p: p.id):
            where = locate("port", port.id)
            for bound in _bounds(port.type):
                self.type_expr(bound, replace(where, field="type"), user)
            for kind in sorted(_named(port.kinds)):
                self.name(kind, "connection kind", replace(where, field="kinds"), user)
            for kind in sorted(port.affected_by):
                at = replace(where, field=f"affected_by.{kind}")
                self.name(kind, "connection kind", at, user)
        for connection in sorted(model.connections.values(), key=lambda c: c.id):
            where = locate("connection", connection.id)
            for bound in _bounds(connection.type):
                self.type_expr(bound, replace(where, field="type"), user)
            for kind in sorted(_named(connection.kinds)):
                self.name(kind, "connection kind", replace(where, field="kinds"), user)
        for invariant in sorted(model.invariants.values(), key=lambda i: i.id):
            where = locate("invariant", invariant.id)
            self.name(invariant.kind, "connection kind", replace(where, field="kind"), user)
            for field, refs in (
                ("from", invariant.from_refs),
                ("to", invariant.to_refs),
                ("within", invariant.within),
                ("unless_through", invariant.unless_through),
            ):
                for ref in sorted(refs):
                    if (kind := selected_kind(ref)) is not None:
                        self.name(kind, "element kind", replace(where, field=field), user)

    def _default_conflicts(self, kind: Kind, where: Location) -> None:
        """K14 where two ancestors' defaults first meet, not again in every descendant."""
        registry = self.registry
        for key in sorted(registry.attributes(kind.name)):
            own = kind.attrs.get(key)
            if own is not None and own.default is not None:
                continue
            from_parents: dict[str, AttrValue] = {}
            for sort in kind.sorts:
                for parent in registry.hierarchy(sort).parents(kind.name):
                    inherited = registry.attributes(parent).get(key)
                    if inherited is not None and inherited.default is not None:
                        from_parents[parent] = inherited.default
            if len(set(from_parents.values())) > 1:
                sources = ", ".join(f"{v!r} from {k}" for k, v in sorted(from_parents.items()))
                self._add(
                    "K14",
                    Severity.ERROR,
                    f"inherits different defaults for attrs.{key} ({sources}): declare one here",
                    replace(where, field=f"attrs.{key}"),
                )

    def kind_name(
        self, name: str, sorts: frozenset[KindSort], where: Location, user: _User
    ) -> None:
        """A kind named in another kind's `refines` or `includes`: of one of its sorts."""
        if any(self.registry.has_kind(name, sort) for sort in sorts):
            self.uses[name].append(Use(where, user.owner))
            if user.is_project:
                self.used.add(owner_of(name))
            self._declared(name, where, user)
            return
        category: Category = SORT_CATEGORY[next(iter(sorts))] if len(sorts) == 1 else "kind"
        self.name(name, category, where, user)


def _unused(project: LoadResult, used: set[str]) -> list[Finding]:
    return [
        Finding(
            "K13",
            Severity.INFO,
            f"pack {pack_id!r} is listed, but nothing in this project uses its names",
            Location(file=CONFIG, field=f"packs.{pack_id}"),
        )
        for pack_id in sorted(set(project.config.packs) - used)
    ]


def _a(category: str) -> str:
    return ("an " if category[0] in "aeiou" else "a ") + category


def _named(kinds: NameSet) -> frozenset[str]:
    """Every name a kind interval mentions."""
    return kinds.must | (kinds.may or frozenset())


def _bounds(interval: Interval) -> list[str]:
    return sorted({bound for bound in (interval.must, interval.may) if bound is not None})


def _atoms(expr: TypeExpr) -> Iterator[Named | DomainValue | DomainRef]:
    match expr:
        case Named() | DomainValue() | DomainRef():
            yield expr
        case Union(members) | Intersection(members):
            for member in sorted(members, key=render):
                yield from _atoms(member)
        case Star(item):
            yield from _atoms(item)
        case Exactly(items):
            for item in items:
                yield from _atoms(item)
        case _:
            return


# ---- cycles


def _cycles(registry: Registry) -> list[Finding]:
    kinds: dict[str, list[str]] = {
        name: sorted(entry.record.refines & registry.kinds.keys())
        for name, entry in registry.kinds.items()
    }
    for name, entry in sorted(registry.kinds.items()):
        for member in sorted(entry.record.includes & registry.kinds.keys()):
            kinds[member].append(name)
    types: dict[str, list[str]] = {}
    for name, entry in registry.types.items():
        edges = sorted(entry.record.refines & registry.types.keys())
        if entry.record.definition is not None:
            owner = entry.origin.owner or PROJECT
            for atom in _atoms(parse_type(entry.record.definition, owner)):
                if isinstance(atom, Named) and atom.name in registry.types:
                    edges.append(atom.name)
        types[name] = edges
    locations: dict[str, Mapping[str, Location]] = {
        "kind": {name: entry.origin.location for name, entry in registry.kinds.items()},
        "type": {name: entry.origin.location for name, entry in registry.types.items()},
    }
    findings: list[Finding] = []
    for category, graph, field in (
        ("kind", kinds, "refines"),
        ("type", types, None),
    ):
        for members in _strongly_connected(graph):
            first = members[0]
            if len(members) == 1 and first not in graph[first]:
                continue
            location = locations[category][first]
            findings.append(
                Finding(
                    "K4",
                    Severity.ERROR,
                    f"{category} cycle through {', '.join(members)}",
                    replace(location, field=field) if field else location,
                )
            )
    return findings


def _strongly_connected(graph: Mapping[str, list[str]]) -> list[list[str]]:
    """Tarjan's algorithm; each component sorted, components in order of their first name."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    components: list[list[str]] = []

    def visit(node: str) -> None:
        index[node] = low[node] = len(index)
        stack.append(node)
        on_stack.add(node)
        for target in graph.get(node, []):
            if target not in index:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in on_stack:
                low[node] = min(low[node], index[target])
        if low[node] == index[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == node:
                    break
            components.append(sorted(component))

    for node in sorted(graph):
        if node not in index:
            visit(node)
    return sorted(components)
