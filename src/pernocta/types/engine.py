"""Three-valued subtyping and emptiness over type expressions (types.md §2.3).

The engine is sound but deliberately incomplete: when it can't decide, it answers unknown
with a reason, and the checker grades that as a possible mismatch, never as an error (P14).
It also implements `SetOps`, so intervals of types grade like intervals of any domain.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from functools import reduce
from pathlib import Path
from typing import Any

from pernocta.sets.domain import Domain, DomainFailure
from pernocta.sets.logic import NO, YES, Answer, Verdict, all_of, any_of
from pernocta.types.ast import (
    ANY,
    NOTHING,
    Atom,
    Bottom,
    DomainRef,
    DomainValue,
    Exactly,
    Intersection,
    Named,
    Star,
    Top,
    TypeExpr,
    Union,
    exactly,
    intersection,
    render,
    star,
    union,
)
from pernocta.types.environment import Environment
from pernocta.types.parser import TypeSyntaxError, parse_type

type Resolved = tuple[Domain[Any], Any]


class TypeEngine:
    def __init__(self, env: Environment) -> None:
        self.env = env
        self._values: dict[DomainValue | DomainRef, Resolved | Verdict] = {}
        children: defaultdict[str, set[str]] = defaultdict(set)
        for name in env.names():
            named = env.named(name)
            if named is not None:
                for parent in named.refines:
                    children[parent].add(name)
        self._children = children

    # ---- SetOps

    def top(self) -> TypeExpr:
        return ANY

    def bottom(self) -> TypeExpr:
        return NOTHING

    def meet(self, a: TypeExpr, b: TypeExpr) -> TypeExpr:
        return intersection(a, b)

    def join(self, a: TypeExpr, b: TypeExpr) -> TypeExpr:
        return union(a, b)

    def leq(self, a: TypeExpr, b: TypeExpr) -> Verdict:
        try:
            return self._leq(a, b, frozenset())
        except DomainFailure as failure:
            return Verdict.unknown(str(failure))

    def is_empty(self, a: TypeExpr) -> Verdict:
        try:
            return self._is_empty(a, frozenset())
        except DomainFailure as failure:
            return Verdict.unknown(str(failure))

    def witness(self, a: TypeExpr, b: TypeExpr) -> str | None:
        """Part of `a` that may lie outside `b`, rendered; None when `a ⊑ b`."""
        try:
            return self._witness(a, b)
        except DomainFailure:
            return render(a)

    def _witness(self, a: TypeExpr, b: TypeExpr) -> str | None:
        if self.leq(a, b).yes:
            return None
        expanded = self._expand(a, frozenset())
        if isinstance(expanded, Verdict):
            return render(a)
        a = expanded[0]
        if isinstance(a, Union):
            for member in sorted(a.members, key=render):
                if not self.leq(member, b).yes:
                    return self._witness(member, b) or render(member)
        if isinstance(a, DomainValue | DomainRef) and isinstance(b, DomainValue | DomainRef):
            ra, rb = self._resolve(a), self._resolve(b)
            if not isinstance(ra, Verdict) and not isinstance(rb, Verdict) and ra[0] is rb[0]:
                return ra[0].witness(ra[1], rb[1]) or render(a)
        return render(a)

    # ---- canonical form and problems

    def canonical(self, expr: TypeExpr) -> TypeExpr:
        """Rewrite inline domain values in their domain's canonical text (rule C11)."""
        match expr:
            case DomainValue(domain_id, _):
                resolved = self._resolve(expr)
                if isinstance(resolved, Verdict):
                    return expr
                try:
                    rewritten = DomainValue(domain_id, resolved[0].render(resolved[1]))
                except DomainFailure:
                    return expr
                # Only if the canonical text still reads back as this one value.
                try:
                    return rewritten if parse_type(render(rewritten)) == rewritten else expr
                except TypeSyntaxError:
                    return expr
            case Union(members):
                return union(*(self.canonical(m) for m in members))
            case Intersection(members):
                return intersection(*(self.canonical(m) for m in members))
            case Star(item):
                return star(self.canonical(item))
            case Exactly(items):
                return exactly(*(self.canonical(i) for i in items))
            case _:
                return expr

    def problems(self, expr: TypeExpr) -> list[str]:
        """Unknown names, unknown domains, unreadable values and unresolvable references."""
        found: list[str] = []

        def walk(e: TypeExpr) -> None:
            match e:
                case Named(name) if self.env.named(name) is None:
                    found.append(f"unknown type name {name!r}")
                case DomainValue() | DomainRef():
                    resolved = self._resolve(e)
                    if isinstance(resolved, Verdict):
                        found.extend(sorted(resolved.reasons))
                case Union(members) | Intersection(members):
                    for member in sorted(members, key=render):
                        walk(member)
                case Star(item):
                    walk(item)
                case Exactly(items):
                    for item in items:
                        walk(item)
                case _:
                    pass

        walk(expr)
        return found

    # ---- names

    def _ancestors(self, name: str) -> frozenset[str]:
        """The name and everything it refines, transitively."""
        seen = {name}
        stack = [name]
        while stack:
            named = self.env.named(stack.pop())
            for parent in named.refines if named else ():
                if parent not in seen:
                    seen.add(parent)
                    stack.append(parent)
        return frozenset(seen)

    def _descendants(self, name: str) -> frozenset[str]:
        """The name and everything that refines it, transitively."""
        seen = {name}
        stack = [name]
        while stack:
            for child in self._children.get(stack.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        return frozenset(seen)

    def _expand(
        self, expr: TypeExpr, seen: frozenset[str]
    ) -> tuple[TypeExpr, frozenset[str]] | Verdict:
        """Replace aliases by their definitions until the expression isn't an alias."""
        while isinstance(expr, Named):
            named = self.env.named(expr.name)
            if named is None or named.definition is None:
                return expr, seen
            if expr.name in seen:
                return Verdict.unknown(f"alias cycle through {expr.name!r}")
            seen = seen | {expr.name}
            expr = named.definition
        return expr, seen

    def _unknown_name(self, expr: TypeExpr) -> Verdict | None:
        if isinstance(expr, Named) and self.env.named(expr.name) is None:
            return Verdict.unknown(f"unknown type name {expr.name!r}")
        return None

    # ---- domain values

    def _resolve(self, atom: DomainValue | DomainRef) -> Resolved | Verdict:
        if atom in self._values:
            return self._values[atom]
        domain = self.env.domain(atom.domain)
        result: Resolved | Verdict
        if domain is None:
            result = Verdict.unknown(f"no pack provides domain {atom.domain!r}")
        else:
            try:
                if isinstance(atom, DomainValue):
                    result = (domain, domain.parse(atom.text))
                elif (escape := _outside(self.env.root_of(atom.owner), atom.path)) is not None:
                    result = Verdict.unknown(escape)
                else:
                    result = (
                        domain,
                        domain.resolve(self.env.root_of(atom.owner), atom.path, atom.fragment),
                    )
            except (ValueError, LookupError, OSError) as error:
                result = Verdict.unknown(f"cannot read {render(atom)}: {error}")
            except DomainFailure as failure:
                result = Verdict.unknown(str(failure))
        self._values[atom] = result
        return result

    def _same_domain(self, atoms: Sequence[TypeExpr]) -> tuple[Domain[Any], list[Any]] | None:
        """If every expression is a readable value of one domain: that domain and the values."""
        values: list[Any] = []
        domain: Domain[Any] | None = None
        for atom in atoms:
            if not isinstance(atom, DomainValue | DomainRef):
                return None
            resolved = self._resolve(atom)
            if isinstance(resolved, Verdict) or (domain is not None and resolved[0] is not domain):
                return None
            domain = resolved[0]
            values.append(resolved[1])
        return None if domain is None else (domain, values)

    def _implements(self, domain: Domain[Any], value: Any, name: str, label: str) -> Verdict:
        """Whether a domain value belongs to an abstract type, or to anything refining it."""
        return any_of(
            Verdict.from_answer(
                domain.implements(value, candidate),
                f"domain {domain.id!r} cannot tell whether {label} is a {candidate}",
            )
            for candidate in sorted(self._descendants(name))
        )

    # ---- subtyping

    def _leq(self, a: TypeExpr, b: TypeExpr, seen: frozenset[str]) -> Verdict:
        if a == b:
            return YES
        expanded_a, expanded_b = self._expand(a, seen), self._expand(b, seen)
        if isinstance(expanded_a, Verdict):
            return expanded_a
        if isinstance(expanded_b, Verdict):
            return expanded_b
        (a, seen_a), (b, seen_b) = expanded_a, expanded_b
        seen = seen_a | seen_b
        if a == b or isinstance(a, Bottom) or isinstance(b, Top):
            return YES
        if isinstance(a, Union):
            return all_of(self._leq(m, b, seen) for m in a.members)
        if isinstance(b, Intersection):
            return all_of(self._leq(a, m, seen) for m in b.members)
        if isinstance(a, Top):
            return NO
        if isinstance(b, Bottom):
            return self._is_empty(a, seen)
        if isinstance(b, Union):
            return self._leq_union(a, b, seen)
        if isinstance(a, Intersection):
            return self._leq_intersection(a, b, seen)
        if isinstance(a, Star | Exactly):
            return self._leq_collection(a, b, seen)
        if isinstance(b, Star | Exactly):
            # A single item is not a collection, unless there are no items at all.
            # REVISIT (types.md §7 Q1): maybe a single item should match a collection of one.
            if (unknown := self._unknown_name(a)) is not None:
                return unknown
            emptiness = self._is_empty(a, seen)
            if emptiness.yes:
                return YES
            if isinstance(a, Named):
                return Verdict.unknown(f"whether a {a.name} can be a collection")
            return NO if emptiness.no else emptiness
        return self._leq_atoms(a, b)

    def _leq_union(self, a: TypeExpr, b: Union, seen: frozenset[str]) -> Verdict:
        member_wise = any_of(self._leq(a, m, seen) for m in b.members)
        if member_wise.yes:
            return YES
        shared = self._same_domain([a, *sorted(b.members, key=render)])
        if shared is not None:
            domain, (value, *alternatives) = shared
            joined = reduce(domain.join, alternatives)
            return Verdict.from_answer(domain.leq(value, joined), _undecidable(domain))
        by_member = self._leq_union_by_atoms(a, b, seen)
        if by_member is not None:
            return by_member
        if self._is_empty(a, seen).yes:
            return YES
        return member_wise | Verdict.unknown(
            f"{render(a)} could still lie across the members of {render(b)}"
        )

    def _leq_union_by_atoms(self, a: TypeExpr, b: Union, seen: frozenset[str]) -> Verdict | None:
        """Decide a domain value against a union member by member, if the domain can split it."""
        if not isinstance(a, DomainValue | DomainRef):
            return None
        resolved = self._resolve(a)
        if isinstance(resolved, Verdict):
            return None
        domain, value = resolved
        atoms = domain.atoms(value)
        if atoms is None:
            return None
        members = sorted(b.members, key=render)
        return all_of(
            any_of(self._leq(DomainValue(domain.id, domain.render(atom)), m, seen) for m in members)
            for atom in atoms
        )

    def _leq_intersection(self, a: Intersection, b: TypeExpr, seen: frozenset[str]) -> Verdict:
        member_wise = any_of(self._leq(m, b, seen) for m in a.members)
        if member_wise.yes:
            return YES
        shared = self._same_domain([*sorted(a.members, key=render), b])
        if shared is not None:
            domain, values = shared
            *parts, target = values
            met = reduce(domain.meet, parts)
            return Verdict.from_answer(domain.leq(met, target), _undecidable(domain))
        if self._is_empty(a, seen).yes:
            return YES
        return member_wise | Verdict.unknown(f"{render(a)} could still lie within {render(b)}")

    def _leq_collection(self, a: Star | Exactly, b: TypeExpr, seen: frozenset[str]) -> Verdict:
        if (unknown := self._unknown_name(b)) is not None:
            return unknown
        # An exact collection with an empty item is empty, and so within anything.
        # A* is never empty: it always contains the empty collection.
        emptiness = self._is_empty(a, seen) if isinstance(a, Exactly) else NO
        if emptiness.yes:
            return YES
        match a, b:
            case Star(item), Star(target):
                return self._leq(item, target, seen)
            case Exactly(items), Star(target):
                return all_of(self._leq(item, target, seen) for item in items)
            case Exactly(items), Exactly(targets):
                return self._leq_exact(items, targets, emptiness, seen)
            case _, Named(name):
                return Verdict.unknown(f"whether a collection can be a {name}")
            case _:
                # A* into an exact collection (the empty collection doesn't fit), or a
                # non-empty collection into a single domain value.
                return NO if emptiness.no else emptiness

    def _leq_exact(
        self,
        items: Sequence[TypeExpr],
        targets: Sequence[TypeExpr],
        emptiness: Verdict,
        seen: frozenset[str],
    ) -> Verdict:
        """`{x₁…xₙ} ⊑ {y₁…yₘ}`. Pairing items proves yes, but failing to pair proves nothing:
        {a|b, c} ⊑ {a|c, b|c} holds although no fixed pairing works. So no is only claimed
        when sizes differ, or some item has values outside every target."""
        if len(items) != len(targets):
            return NO if emptiness.no else emptiness
        pairs = [[self._leq(x, y, seen) for y in targets] for x in items]
        if _perfect_matching([[v.yes for v in row] for row in pairs]):
            return YES
        cover = union(*targets)
        if emptiness.no and any(self._leq(x, cover, seen).no for x in items):
            return NO
        return _undecided_pairing(pairs)

    def _leq_atoms(self, a: Atom, b: Atom) -> Verdict:
        for expr in (a, b):
            if (unknown := self._unknown_name(expr)) is not None:
                return unknown
        if isinstance(a, Named) and isinstance(b, Named):
            return Verdict.of(b.name in self._ancestors(a.name))
        if isinstance(a, Named):
            return Verdict.unknown(f"whether every {a.name} is a {render(b)}")
        resolved_a = self._resolve(a)
        if isinstance(resolved_a, Verdict):
            return resolved_a
        domain_a, value_a = resolved_a
        if isinstance(b, Named):
            return self._implements(domain_a, value_a, b.name, render(a))
        resolved_b = self._resolve(b)
        if isinstance(resolved_b, Verdict):
            return resolved_b
        domain_b, value_b = resolved_b
        if domain_a is not domain_b:
            return Verdict.unknown(f"{render(a)} and {render(b)} are in different domains")
        return Verdict.from_answer(domain_a.leq(value_a, value_b), _undecidable(domain_a))

    # ---- emptiness

    def _is_empty(self, a: TypeExpr, seen: frozenset[str]) -> Verdict:
        expanded = self._expand(a, seen)
        if isinstance(expanded, Verdict):
            return expanded
        a, seen = expanded
        match a:
            case Bottom():
                return YES
            case Top() | Star():
                return NO  # every A* contains the empty collection
            case Named():
                # Abstract types are taken to be inhabited.
                return self._unknown_name(a) or NO
            case DomainValue() | DomainRef():
                resolved = self._resolve(a)
                if isinstance(resolved, Verdict):
                    return resolved
                domain, value = resolved
                return Verdict.from_answer(domain.is_empty(value), _undecidable(domain))
            case Union(members):
                return all_of(self._is_empty(m, seen) for m in members)
            case Exactly(items):
                return any_of(self._is_empty(i, seen) for i in items)
            case Intersection(members):
                return self._intersection_empty(list(members), seen)

    def _intersection_empty(self, members: list[TypeExpr], seen: frozenset[str]) -> Verdict:
        flat: list[TypeExpr] = []
        for member in members:
            expanded = self._expand(member, seen)
            if isinstance(expanded, Verdict):
                return expanded
            match expanded[0]:
                case Bottom():
                    return YES
                case Top():
                    continue
                case Intersection(inner):
                    flat.extend(inner)
                case other:
                    flat.append(other)
        for index, member in enumerate(flat):
            if isinstance(member, Union):
                rest = flat[:index] + flat[index + 1 :]
                return all_of(self._intersection_empty([*rest, m], seen) for m in member.members)
        if any(self._is_empty(m, seen).yes for m in flat):
            return YES
        collections = [m for m in flat if isinstance(m, Star | Exactly)]
        atoms: list[Atom] = [m for m in flat if isinstance(m, Named | DomainValue | DomainRef)]
        if collections and atoms:
            named = [a for a in atoms if isinstance(a, Named)]
            if len(named) < len(atoms):
                return YES  # a domain value is a single item, never a collection
            return Verdict.unknown(f"whether a collection can be a {named[0].name}")
        if collections:
            return self._collections_empty(collections, seen)
        return self._atoms_empty(atoms)

    def _collections_empty(
        self, collections: list[Star | Exactly], seen: frozenset[str]
    ) -> Verdict:
        stars = [c.item for c in collections if isinstance(c, Star)]
        exacts = [c.items for c in collections if isinstance(c, Exactly)]
        if not exacts:
            return NO  # the empty collection belongs to every A*
        if len({len(items) for items in exacts}) > 1:
            return YES
        constrained = [intersection(item, *stars) for item in exacts[0]]
        if len(exacts) == 1:
            return any_of(self._is_empty(item, seen) for item in constrained)
        if len(exacts) == 2:
            # Exact here: a common collection exists iff the items pair up with overlapping types.
            overlaps = [
                [~self._is_empty(intersection(x, y), seen) for y in exacts[1]] for x in constrained
            ]
            if _perfect_matching([[v.yes for v in row] for row in overlaps]):
                return NO
            if not _perfect_matching([[not v.no for v in row] for row in overlaps]):
                return YES
            return _undecided_pairing(overlaps)
        return Verdict.unknown("intersection of more than two exact collections")

    def _atoms_empty(self, atoms: list[Atom]) -> Verdict:
        for atom in atoms:
            if (unknown := self._unknown_name(atom)) is not None:
                return unknown
        names = [a.name for a in atoms if isinstance(a, Named)]
        values = [a for a in atoms if not isinstance(a, Named)]
        if values:
            shared = self._same_domain(values)
            if shared is None:
                problems = [r for v in values if isinstance(r := self._resolve(v), Verdict)]
                return (
                    Verdict.unknown("intersection across different domains")
                    if not problems
                    else problems[0]
                )
            domain, parts = shared
            met = reduce(domain.meet, parts)
            emptiness = Verdict.from_answer(domain.is_empty(met), _undecidable(domain))
            if emptiness.yes or not names:
                return emptiness
            label = render(intersection(*values))
            implemented = all_of(self._implements(domain, met, name, label) for name in names)
            if implemented.yes:
                return emptiness
            return emptiness & Verdict.unknown(f"whether {label} meets {', '.join(sorted(names))}")
        lowest = [n for n in names if all(other in self._ancestors(n) for other in names)]
        if lowest:
            return NO  # one name refines all the others, and abstract types are inhabited
        return Verdict.unknown(f"whether {', '.join(sorted(names))} share members")


def _undecidable(domain: Domain[Any]) -> str:
    return f"undecidable in domain {domain.id!r}"


def _undecided_pairing(verdicts: list[list[Verdict]]) -> Verdict:
    reasons = frozenset(r for row in verdicts for v in row for r in v.reasons)
    return Verdict(
        Answer.UNKNOWN, reasons or frozenset({"no definite pairing of collection items"})
    )


def _perfect_matching(allowed: list[list[bool]]) -> bool:
    """Kuhn's augmenting-path algorithm on a small square boolean matrix."""
    size = len(allowed)
    owner: list[int | None] = [None] * size

    def assign(row: int, visited: set[int]) -> bool:
        for column in range(size):
            if allowed[row][column] and column not in visited:
                visited.add(column)
                current = owner[column]
                if current is None or assign(current, visited):
                    owner[column] = row
                    return True
        return False

    return all(assign(row, set()) for row in range(size))


def _outside(root: Path, path: str) -> str | None:
    """Why a type-source path may not be read: it must stay inside its owner's directory."""
    target = (root / path).resolve()
    if path.startswith("/") or not target.is_relative_to(root.resolve()):
        return f"type source {path} leads outside its owner's directory"
    return None
