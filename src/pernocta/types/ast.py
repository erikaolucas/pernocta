"""Type expressions (types.md §2): syntax tree, normal form and canonical text.

Build expressions through `union`, `intersection`, `star` and `exactly`; they keep the
tree in normal form (nested unions and intersections flattened, `any` and `nothing`
absorbed, duplicates removed), so structural equality is semantic equality of syntax.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Top:
    """`any`."""


@dataclass(frozen=True, slots=True)
class Bottom:
    """`nothing`."""


ANY = Top()
NOTHING = Bottom()


@dataclass(frozen=True, slots=True)
class Named:
    """A registry name: an abstract type or an alias."""

    name: str


@dataclass(frozen=True, slots=True)
class DomainValue:
    """`<domain>:<text>`; the domain plugin interprets the text."""

    domain: str
    text: str


@dataclass(frozen=True, slots=True)
class DomainRef:
    """`<domain>:@<path>#<fragment>`: a definition inside a type source."""

    domain: str
    path: str
    fragment: str


@dataclass(frozen=True, slots=True)
class Union:
    members: frozenset[TypeExpr]


@dataclass(frozen=True, slots=True)
class Intersection:
    members: frozenset[TypeExpr]


@dataclass(frozen=True, slots=True)
class Star:
    """`A*`: a collection of zero or more items, each of type A."""

    item: TypeExpr


@dataclass(frozen=True, slots=True)
class Exactly:
    """`{A, B, …}`: a collection of exactly these items. Items are kept sorted (a multiset)."""

    items: tuple[TypeExpr, ...]


type TypeExpr = (
    Top | Bottom | Named | DomainValue | DomainRef | Union | Intersection | Star | Exactly
)
type Atom = Named | DomainValue | DomainRef


def union(*members: TypeExpr) -> TypeExpr:
    flat: set[TypeExpr] = set()
    for member in members:
        match member:
            case Top():
                return ANY
            case Bottom():
                continue
            case Union(inner):
                flat |= inner
            case _:
                flat.add(member)
    if not flat:
        return NOTHING
    if len(flat) == 1:
        return next(iter(flat))
    return Union(frozenset(flat))


def intersection(*members: TypeExpr) -> TypeExpr:
    flat: set[TypeExpr] = set()
    for member in members:
        match member:
            case Bottom():
                return NOTHING
            case Top():
                continue
            case Intersection(inner):
                flat |= inner
            case _:
                flat.add(member)
    if not flat:
        return ANY
    if len(flat) == 1:
        return next(iter(flat))
    return Intersection(frozenset(flat))


def star(item: TypeExpr) -> TypeExpr:
    return Star(item)


def exactly(*items: TypeExpr) -> TypeExpr:
    if not items:
        raise ValueError("an exact collection needs at least one item")
    return Exactly(tuple(sorted(items, key=render)))


# ---- canonical text (types.md §2.2): `*` binds tightest, then `&`, then `|`

_ALT, _INTER, _POST = 0, 1, 2


def render(expr: TypeExpr) -> str:
    return _render(expr, _ALT)


def _render(expr: TypeExpr, context: int) -> str:
    match expr:
        case Top():
            return "any"
        case Bottom():
            return "nothing"
        case Named(name):
            return name
        case DomainValue(domain, text):
            return f"{domain}:{text}"
        case DomainRef(domain, path, fragment):
            return f"{domain}:@{path}#{fragment}"
        case Exactly(items):
            return "{" + ", ".join(_render(item, _ALT) for item in items) + "}"
        case Star(item):
            inner = _render(item, _ALT)
            # Domain text could swallow a trailing `*`, so domain atoms are parenthesised too.
            if isinstance(item, Union | Intersection | Star | DomainValue | DomainRef):
                inner = f"({inner})"
            return f"{inner}*"
        case Intersection(members):
            text = " & ".join(sorted(_render(m, _POST) for m in members))
            return f"({text})" if context > _INTER else text
        case Union(members):
            text = " | ".join(sorted(_render(m, _INTER) for m in members))
            return f"({text})" if context > _ALT else text
