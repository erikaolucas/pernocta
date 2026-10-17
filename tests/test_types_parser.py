from __future__ import annotations

import pytest
from conftest import EXAMPLE
from hypothesis import given
from hypothesis import strategies as st

from pernocta.model import Interval
from pernocta.model.names import REGISTRY_NAME
from pernocta.store import ModelStore
from pernocta.types import (
    ANY,
    NOTHING,
    DomainRef,
    DomainValue,
    Exactly,
    Intersection,
    Named,
    Star,
    TypeExpr,
    TypeSyntaxError,
    Union,
    exactly,
    intersection,
    parse_type,
    render,
    star,
    union,
)


def test_precedence() -> None:
    expr = parse_type("a | b & c*")
    assert expr == Union(
        frozenset({Named("a"), Intersection(frozenset({Named("b"), Star(Named("c"))}))})
    )
    assert render(expr) == "a | b & c*"
    assert render(parse_type("(a | b) & c")) == "(a | b) & c"
    assert render(parse_type("(a | b)*")) == "(a | b)*"


def test_normal_form() -> None:
    assert parse_type("a | a") == Named("a")
    assert parse_type("a | nothing") == Named("a")
    assert parse_type("any | a") == ANY
    assert parse_type("a & any") == Named("a")
    assert parse_type("a & nothing") == NOTHING
    assert render(parse_type("{b, a}")) == "{a, b}"
    assert parse_type("b | a") == parse_type("a | b")


def test_domain_values() -> None:
    assert parse_type('json:{"enum":["a|b"],"x":[1,2]} | b') == union(
        DomainValue("json", '{"enum":["a|b"],"x":[1,2]}'), Named("b")
    )
    assert parse_type("python.symbol:pydantic:BaseModel") == DomainValue(
        "python.symbol", "pydantic:BaseModel"
    )
    assert parse_type("json:@pernocta/types/x.schema.json#/$defs/observed") == DomainRef(
        "json", "pernocta/types/x.schema.json", "/$defs/observed"
    )
    # A trailing `*` belongs to the domain text; parenthesise to make a collection.
    assert parse_type("json:x*") == DomainValue("json", "x*")
    assert parse_type("(json:x)*") == Star(DomainValue("json", "x"))
    assert render(Star(DomainValue("json", "x"))) == "(json:x)*"


@pytest.mark.parametrize(
    "bad",
    ["", "a |", "(a", "json:", "json:{", "{}", "Request", "json:@path", "a b", '"x"', "a ** )"],
)
def test_syntax_errors(bad: str) -> None:
    with pytest.raises(TypeSyntaxError):
        parse_type(bad)


def test_every_type_in_the_example_project_is_canonical() -> None:
    model = ModelStore(EXAMPLE).load().model
    texts: list[str] = []

    def bounds(interval: Interval) -> None:
        texts.extend(t for t in (interval.must, interval.may) if t is not None)

    for port in model.ports.values():
        bounds(port.sends)
        bounds(port.accepts)
    for connection in model.connections.values():
        for interval in connection.carries.values():
            bounds(interval)
    for protocol in model.protocols.values():
        texts.extend(message.type for message in protocol.messages)
    for type_def in model.types.values():
        if type_def.definition:
            texts.append(type_def.definition)
    assert len(texts) >= 10
    for text in texts:
        assert render(parse_type(text)) == text


registry_names = st.from_regex(REGISTRY_NAME, fullmatch=True).filter(
    lambda n: n not in ("any", "nothing")
)
domain_texts = st.from_regex(r"[A-Za-z0-9:._@-]{0,8}[A-Za-z0-9.]", fullmatch=True).filter(
    lambda t: not t.startswith("@")
)
atoms: st.SearchStrategy[TypeExpr] = st.one_of(
    st.just(ANY),
    st.just(NOTHING),
    registry_names.map(Named),
    st.builds(DomainValue, registry_names, domain_texts),
)


def _extend(children: st.SearchStrategy[TypeExpr]) -> st.SearchStrategy[TypeExpr]:
    return st.one_of(
        st.lists(children, min_size=2, max_size=3).map(lambda m: union(*m)),
        st.lists(children, min_size=2, max_size=3).map(lambda m: intersection(*m)),
        children.map(star),
        st.lists(children, min_size=1, max_size=3).map(lambda items: exactly(*items)),
    )


expressions = st.recursive(atoms, _extend, max_leaves=8)


@given(expressions)
def test_render_parse_round_trip(expr: TypeExpr) -> None:
    text = render(expr)
    assert parse_type(text) == expr
    assert render(parse_type(text)) == text


def test_exactly_needs_items() -> None:
    with pytest.raises(ValueError):
        exactly()
    assert isinstance(exactly(Named("a")), Exactly)
