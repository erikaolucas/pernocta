"""Type expressions (types.md §2): syntax tree, normal form and canonical text.

Build expressions through `union`, `intersection`, `star` and `exactly`; they keep the
tree in normal form (nested unions and intersections flattened, `any` and `nothing`
absorbed, duplicates removed), so structural equality is semantic equality of syntax.
"""

from __future__ import annotations

from dataclasses import dataclass

from pernocta.vocabulary import ANY_TYPE, NOTHING_TYPE, PROJECT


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
    """`<domain>:<text>`; the domain's pack interprets the text."""

    domain: str
    text: str


@dataclass(frozen=True, slots=True)
class DomainRef:
    """`<domain>:@<path>#<fragment>`: a definition inside a type source.

    `path` is relative to the root of `owner`, the project or pack whose file holds the
    expression (ADR 0014 §1). The owner is part of the reference's identity, since two
    packs' `types/x.json` are different files, but not of its text.
    """

    domain: str
    path: str
    fragment: str
    owner: str = PROJECT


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
    # Absorption: a | (a & b) is a.
    flat = {m for m in flat if not (isinstance(m, Intersection) and m.members & (flat - {m}))}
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
    # Absorption: a & (a | b) is a.
    flat = {m for m in flat if not (isinstance(m, Union) and m.members & (flat - {m}))}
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
            return ANY_TYPE
        case Bottom():
            return NOTHING_TYPE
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
