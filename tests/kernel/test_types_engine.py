"""The type engine: worked rules, the import example of types.md §6, and soundness."""

from __future__ import annotations

from itertools import combinations_with_replacement
from typing import Any, ClassVar

from hypothesis import given, settings
from hypothesis import strategies as st

from pernocta.model import Interval
from pernocta.sets import Answer, Bounds, Domain, FinitePoset, Grade, grade_flow
from pernocta.sets.bounds import bounds_from_interval
from pernocta.types import (
    ANY,
    NOTHING,
    DomainValue,
    Exactly,
    Intersection,
    NamedType,
    Star,
    StaticEnvironment,
    TypeEngine,
    TypeExpr,
    Union,
    exactly,
    intersection,
    parse_type,
    render,
    star,
    union,
)


class JsonLike(FinitePoset):
    """Stand-in for a JSON pack: every value implements `request` and `response`."""

    def implements(self, value: frozenset[str], name: str) -> Answer:
        return Answer.YES if name in ("request", "response") else Answer.NO


class Symbols(FinitePoset):
    """Stand-in for `python.symbol`: knows which exported symbols are functions or variables."""

    KINDS: ClassVar[dict[str, str]] = {
        "b:x": "python.function",
        "b:y": "python.variable",
        "b:z": "python.function",
    }

    def implements(self, value: frozenset[str], name: str) -> Answer:
        return Answer.of(bool(value) and all(self.KINDS[s] == name for s in value))


class Lower(Domain[str]):
    """A domain whose canonical text is lower case."""

    id = "lower"

    def top(self) -> str:
        return "*"

    def bottom(self) -> str:
        return ""

    def meet(self, a: str, b: str) -> str:
        return a if a == b else ""

    def join(self, a: str, b: str) -> str:
        return a if a == b else "*"

    def leq(self, a: str, b: str) -> Answer:
        return Answer.of(a in ("", b) or b == "*")

    def is_empty(self, a: str) -> Answer:
        return Answer.of(a == "")

    def parse(self, text: str) -> str:
        return text.lower()

    def render(self, value: str) -> str:
        return value


ENV = StaticEnvironment(
    types={
        "message": NamedType("message"),
        "request": NamedType("request", refines=("message",)),
        "response": NamedType("response", refines=("message",)),
        "error": NamedType("error"),
        "python.class": NamedType("python.class"),
        "python.function": NamedType("python.function"),
        "python.module": NamedType("python.module"),
        "python.variable": NamedType("python.variable"),
        "custom.reply": NamedType("custom.reply", definition=parse_type("request | response")),
        "custom.loop_a": NamedType("custom.loop_a", definition=parse_type("custom.loop_b")),
        "custom.loop_b": NamedType("custom.loop_b", definition=parse_type("custom.loop_a")),
    },
    domains={
        "json": JsonLike("json", {"obj": [], "num": [], "null": []}),
        "python.symbol": Symbols("python.symbol", {name: [] for name in Symbols.KINDS}),
        "lower": Lower(),
        "toy": FinitePoset("toy", {"a": [], "b": [], "c": []}),
    },
)
ENGINE = TypeEngine(ENV)


def leq(a: str, b: str) -> Answer:
    return ENGINE.leq(parse_type(a), parse_type(b)).answer


def test_named_types() -> None:
    assert leq("request", "message") is Answer.YES
    assert leq("message", "request") is Answer.NO
    assert leq("request", "response") is Answer.NO
    assert leq("custom.reply", "message") is Answer.YES
    verdict = ENGINE.leq(parse_type("widget"), parse_type("message"))
    assert verdict.answer is Answer.UNKNOWN and verdict.reasons == {"unknown type name 'widget'"}
    cycle = ENGINE.leq(parse_type("custom.loop_a"), parse_type("message"))
    assert cycle.answer is Answer.UNKNOWN and "alias cycle" in next(iter(cycle.reasons))


def test_domain_values_and_abstract_types() -> None:
    assert leq("json:obj", "request") is Answer.YES  # JSON implements request…
    assert leq("json:obj", "message") is Answer.YES  # …and so everything request refines
    assert leq("json:obj", "error") is Answer.NO
    assert leq("request", "json:obj") is Answer.UNKNOWN
    assert leq("json:obj", "json:obj | json:null") is Answer.YES
    assert leq("json:num", "json:obj | json:null") is Answer.NO
    assert leq("toy:a", "json:obj") is Answer.UNKNOWN  # different domains
    missing = ENGINE.leq(parse_type("yaml:x"), parse_type("any & request"))
    assert missing.reasons == {"no pack provides domain 'yaml'"}
    unreadable = ENGINE.leq(parse_type("toy:q"), parse_type("toy:a"))
    assert unreadable.answer is Answer.UNKNOWN and "cannot read toy:q" in next(
        iter(unreadable.reasons)
    )


def test_import_example_from_types_md() -> None:
    protocol = "(python.class | python.function | python.module | python.variable)*"
    exported = "(python.symbol:b:x | python.symbol:b:y | python.symbol:b:z)*"
    stage_1 = "(python.class | python.function)*"
    stage_2 = "{python.symbol:b:x, python.symbol:b:z}"
    assert leq(stage_1, protocol) is Answer.YES
    assert leq(stage_2, protocol) is Answer.YES
    assert leq(stage_2, exported) is Answer.YES
    assert leq(stage_2, "any") is Answer.YES
    assert leq(stage_2, stage_1) is Answer.YES  # both are functions
    # Importing the variable y breaks stage 1's "not variables".
    assert leq("{python.symbol:b:y}", stage_1) is Answer.NO


def test_collections() -> None:
    assert leq("toy:a*", "toy:a*") is Answer.YES
    assert leq("(toy:a)*", "(toy:a | toy:b)*") is Answer.YES
    assert leq("(toy:a)*", "{toy:a}") is Answer.NO  # the empty collection doesn't fit
    assert leq("{toy:a, toy:b}", "{toy:b, toy:a}") is Answer.YES
    assert leq("{toy:a}", "{toy:a, toy:a}") is Answer.NO
    assert leq("{nothing}", "toy:a") is Answer.YES  # an empty collection type is within anything
    # True, but not provable by pairing items: the engine must not say no.
    assert leq("{toy:a | toy:b, toy:c}", "{toy:a | toy:c, toy:b | toy:c}") is not Answer.NO


def test_emptiness() -> None:
    def empty(text: str) -> Answer:
        return ENGINE.is_empty(parse_type(text)).answer

    assert empty("nothing") is Answer.YES
    assert empty("toy:a & toy:b") is Answer.YES
    assert empty("toy:a & (toy:a | toy:b)") is Answer.NO
    assert empty("(toy:a)* & (toy:b)*") is Answer.NO  # both contain the empty collection
    assert empty("{toy:a} & {toy:b}") is Answer.YES
    assert empty("{toy:a} & toy:a") is Answer.YES  # an item is never a collection
    assert empty("request & response") is Answer.UNKNOWN
    assert empty("request & message") is Answer.NO
    assert empty("json:obj & request") is Answer.NO


def test_grading_with_types() -> None:
    def bounds(must: str | None, may: str | None) -> Bounds[TypeExpr]:
        return bounds_from_interval(Interval(must=must, may=may), parse_type, ENGINE)

    producer = bounds("json:obj | json:null", "json:obj | json:null | json:num")
    graded = grade_flow(ENGINE, producer, bounds("json:obj", "json:obj"))
    assert graded.grade is Grade.KNOWN
    assert graded.witness == "null"
    assert (
        grade_flow(ENGINE, bounds(None, "request"), bounds("message", "message")).grade
        is Grade.SAFE
    )


def test_canonical_and_problems() -> None:
    assert ENGINE.canonical(parse_type("lower:ABC | request")) == parse_type("lower:abc | request")
    assert ENGINE.problems(parse_type("widget | yaml:x | toy:a")) == [
        "unknown type name 'widget'",
        "no pack provides domain 'yaml'",
    ]


# ---- soundness against an explicit model of values -------------------------------------
#
# Items are the toy domain's a, b, c, plus z, a value of some other domain. Collections are
# multisets of up to two items. Whenever the engine answers yes or no, the brute-force sets
# must agree; unknown is always allowed.

TOY = ENV.domains["toy"]
ITEMS = ("a", "b", "c", "z")
COLLECTIONS = [tuple(c) for n in range(3) for c in combinations_with_replacement(ITEMS, n)]
EVERYTHING: frozenset[Any] = frozenset(ITEMS) | frozenset(COLLECTIONS)


def meaning(expr: TypeExpr) -> frozenset[Any]:
    match expr:
        case DomainValue("toy", text):
            return frozenset(TOY.parse(text))
        case Union(members):
            return frozenset[Any]().union(*(meaning(m) for m in members))
        case Intersection(members):
            result = EVERYTHING
            for member in members:
                result &= meaning(member)
            return result
        case Star(item):
            allowed = meaning(item) & frozenset(ITEMS)
            return frozenset(c for c in COLLECTIONS if all(i in allowed for i in c))
        case Exactly(items):
            sets = [meaning(i) & frozenset(ITEMS) for i in items]
            return frozenset(
                c for c in COLLECTIONS if len(c) == len(items) and _assignable(list(c), sets)
            )
        case _:
            return EVERYTHING if expr == ANY else frozenset()


def _assignable(values: list[str], sets: list[frozenset[Any]]) -> bool:
    if not values:
        return True
    first, rest = values[0], values[1:]
    return any(
        first in s and _assignable(rest, sets[:i] + sets[i + 1 :]) for i, s in enumerate(sets)
    )


toy_values = st.frozensets(st.sampled_from("abc")).map(lambda v: DomainValue("toy", TOY.render(v)))
item_level = st.recursive(
    st.one_of(st.just(ANY), st.just(NOTHING), toy_values),
    lambda children: st.lists(children, min_size=2, max_size=2).flatmap(
        lambda pair: st.sampled_from([union(*pair), intersection(*pair)])
    ),
    max_leaves=4,
)
collection_level = st.one_of(
    item_level.map(star), st.lists(item_level, min_size=1, max_size=2).map(lambda i: exactly(*i))
)
expressions = st.recursive(
    st.one_of(item_level, collection_level),
    lambda children: st.lists(children, min_size=2, max_size=2).flatmap(
        lambda pair: st.sampled_from([union(*pair), intersection(*pair)])
    ),
    max_leaves=6,
)


@settings(max_examples=400)
@given(expressions, expressions)
def test_subtyping_is_sound(a: TypeExpr, b: TypeExpr) -> None:
    verdict = ENGINE.leq(a, b)
    holds = meaning(a) <= meaning(b)
    if verdict.yes:
        assert holds, f"engine said yes: {render(a)} ⊑ {render(b)}"
    if verdict.no:
        assert not holds, f"engine said no: {render(a)} ⊑ {render(b)}"


@settings(max_examples=400)
@given(expressions)
def test_emptiness_is_sound(a: TypeExpr) -> None:
    verdict = ENGINE.is_empty(a)
    if verdict.yes:
        assert not meaning(a), f"engine said empty: {render(a)}"
    if verdict.no:
        assert meaning(a), f"engine said non-empty: {render(a)}"


def test_absorption_and_members() -> None:
    # Lattice laws, applied when building: a & (a | b) is a, and a | (a & b) is a.
    a, b = parse_type("request"), parse_type("widget")
    assert intersection(a, union(a, b)) == a
    assert union(a, intersection(a, b)) == a
    # A member lies within its union, and an intersection within its members, even where
    # the member can't be expanded (an unknown name, a domain nobody provides).
    assert leq("widget", "widget | request") is Answer.YES
    assert leq("yaml:x | widget", "yaml:x | widget | request") is Answer.YES
    assert leq("yaml:x & request", "yaml:x") is Answer.YES
    assert leq("yaml:x", "widget | request") is Answer.UNKNOWN
