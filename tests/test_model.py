from __future__ import annotations

from pernocta.model import Connection, Element, Interval, Model, Port


def _model() -> Model:
    elements = {
        "E-SYSTEM00": Element(id="E-SYSTEM00", name="quakelog"),
        "E-STORE000": Element(
            id="E-STORE000", name="event_store", parents=frozenset({"E-SYSTEM00"})
        ),
        "E-SYNC0000": Element(id="E-SYNC0000", name="sync", parents=frozenset({"E-SYSTEM00"})),
        "E-SQL00000": Element(id="E-SQL00000", name="sql", parents=frozenset({"E-STORE000"})),
    }
    ports = {
        "P-UPSERT00": Port(
            id="P-UPSERT00", element="E-STORE000", name="upsert", direction="consumes"
        ),
        "P-WRITE000": Port(
            id="P-WRITE000", element="E-SYNC0000", name="write", direction="produces"
        ),
    }
    connections = {
        "C-WRITE000": Connection(
            id="C-WRITE000",
            from_port="P-WRITE000",
            to_port="P-UPSERT00",
            protocol=Interval.exactly("python.call@>=3.12"),
        ),
    }
    return Model(elements=elements, ports=ports, connections=connections)


def test_children_and_top_level() -> None:
    model = _model()
    assert model.children(None) == ("E-SYSTEM00",)
    assert model.children("E-SYSTEM00") == ("E-STORE000", "E-SYNC0000")
    assert model.children("E-SQL00000") == ()


def test_ancestors_and_paths() -> None:
    model = _model()
    assert model.ancestors("E-SQL00000") == ("E-STORE000", "E-SYSTEM00")
    assert model.path("E-SQL00000") == "quakelog.event_store.sql"
    assert model.port_path("P-UPSERT00") == "quakelog.event_store:upsert"


def test_ports_and_connections_indexes() -> None:
    model = _model()
    assert model.ports_of("E-STORE000") == ("P-UPSERT00",)
    assert model.connections_of("P-UPSERT00") == ("C-WRITE000",)
    assert model.connections_of("P-WRITE000") == ("C-WRITE000",)


def test_cycles_and_missing_parents_have_no_path() -> None:
    model = Model(
        elements={
            "E-AAAAAAAA": Element(id="E-AAAAAAAA", name="a", parents=frozenset({"E-BBBBBBBB"})),
            "E-BBBBBBBB": Element(id="E-BBBBBBBB", name="b", parents=frozenset({"E-AAAAAAAA"})),
            "E-CCCCCCCC": Element(id="E-CCCCCCCC", name="c", parents=frozenset({"E-AAAAAAAA"})),
            "E-DDDDDDDD": Element(id="E-DDDDDDDD", name="d", parents=frozenset({"E-MISSING0"})),
        }
    )
    assert model.in_cycle("E-AAAAAAAA")
    assert model.in_cycle("E-BBBBBBBB")
    assert not model.in_cycle("E-CCCCCCCC")  # leads into a cycle, but isn't part of it
    assert model.path("E-CCCCCCCC") is None
    assert model.path("E-DDDDDDDD") is None
    assert model.ancestors("E-AAAAAAAA") == ("E-BBBBBBBB",)


def test_interval_helpers() -> None:
    assert Interval().is_top
    assert Interval.exactly("x").exact == "x"
    assert Interval(must="a", may="b").exact is None
    assert not Interval(basis="open").is_top
