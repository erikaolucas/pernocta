"""Views (ADR 0021 §1, §8; record-format §3.4, revision 14): what a view draws, and the
checks on view records."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta.model import Element, Model, View
from pernocta.store import LoadError, ModelStore
from pernocta.store.integrity import integrity_findings
from pernocta.store.problems import Location
from pernocta.views import drawn, primary_view

# system ─┬─ a ─┬─ a1
#         │     └─ shared ── deep
#         └─ b
# other
ELEMENTS = {
    "E-SYSTEM00": Element(id="E-SYSTEM00", name="system"),
    "E-A0000000": Element(id="E-A0000000", name="a", parent="E-SYSTEM00"),
    "E-B0000000": Element(id="E-B0000000", name="b", parent="E-SYSTEM00"),
    "E-A1000000": Element(id="E-A1000000", name="a1", parent="E-A0000000"),
    "E-SHARED00": Element(id="E-SHARED00", name="shared", parent="E-A0000000"),
    "E-DEEP0000": Element(id="E-DEEP0000", name="deep", parent="E-SHARED00"),
    "E-0THER000": Element(id="E-0THER000", name="other"),
}
MODEL = Model(elements=ELEMENTS)


def _view(name: str = "v", **fields: object) -> View:
    return View(id="V-00000000", name=name, **fields)  # type: ignore[arg-type]


def test_curated_views_draw_what_they_list() -> None:
    assert drawn(MODEL, _view(elements=frozenset({"E-A0000000", "E-0THER000"}))) == {
        "E-A0000000",
        "E-0THER000",
    }
    assert drawn(MODEL, _view(elements=frozenset({"E-MISSING0"}))) == frozenset()


def test_depth_below_an_element_or_the_top() -> None:
    one = drawn(MODEL, _view(of="E-SYSTEM00", depth=1))
    assert one == {"E-A0000000", "E-B0000000"}
    two = drawn(MODEL, _view(of="E-SYSTEM00", depth=2))
    assert two == {"E-A0000000", "E-B0000000", "E-A1000000", "E-SHARED00"}
    assert drawn(MODEL, _view(name="root", depth=1)) == {"E-SYSTEM00", "E-0THER000"}
    assert drawn(MODEL, _view(of="E-SYSTEM00")) == frozenset()  # depth 0: nothing below


def test_expanded_and_hidden() -> None:
    expanded = drawn(MODEL, _view(of="E-SYSTEM00", depth=1, expanded=frozenset({"E-A0000000"})))
    assert expanded == {"E-A0000000", "E-B0000000", "E-A1000000", "E-SHARED00"}
    nested = drawn(
        MODEL,
        _view(of="E-SYSTEM00", depth=1, expanded=frozenset({"E-A0000000", "E-SHARED00"})),
    )
    assert "E-DEEP0000" in nested  # expansion of an element expansion drew
    hidden = drawn(
        MODEL,
        _view(
            of="E-SYSTEM00",
            depth=3,
            hidden=frozenset({"E-SHARED00"}),
            elements=frozenset({"E-DEEP0000"}),
        ),
    )
    assert "E-SHARED00" not in hidden and "E-DEEP0000" in hidden  # listed stays
    assert "E-SYSTEM00" not in drawn(
        MODEL, _view(of="E-SYSTEM00", depth=1, elements=frozenset({"E-SYSTEM00"}))
    )


def _codes(model: Model) -> list[tuple[str, str | None, str]]:
    findings = integrity_findings(model, lambda key: Location(record=key))
    return [(f.code, f.location.field, f.message) for f in findings if f.location.record]


def test_view_checks() -> None:
    views = {
        "V-00000001": View(
            id="V-00000001",
            name="one",
            of="E-SYSTEM00",
            depth=1,
            primary=True,
            expanded=frozenset({"E-0THER000"}),
            hidden=frozenset({"E-DEEP0000"}),
        ),
        "V-00000002": View(id="V-00000002", name="two", of="E-SYSTEM00", primary=True),
        "V-00000003": View(id="V-00000003", name="three", primary=True),
        "V-00000004": View(id="V-00000004", name="four", of="E-MISSING0"),
    }
    found = _codes(Model(elements=ELEMENTS, views=views))
    assert ("D7", "of", "element E-MISSING0 does not exist") in found
    s4 = sorted(field or "" for code, field, _ in found if code == "S4")
    assert s4 == ["expanded", "hidden"]
    s10 = [(field, message) for code, field, message in found if code == "S10"]
    assert ("primary", "a primary view must be of an element: entering opens it") in s10
    assert any("another primary view, V-00000001" in message for _, message in s10)
    assert primary_view(Model(elements=ELEMENTS, views=views), "E-SYSTEM00") == views["V-00000001"]
    assert primary_view(MODEL, "E-SYSTEM00") is None


def test_view_records_round_trip(empty_project: Path) -> None:
    view = View(
        id="V-00000001",
        name="root",
        depth=1,
        primary=False,
        elements=frozenset({"E-0THER000"}),
        expanded=frozenset({"E-SYSTEM00"}),
        hidden=frozenset({"E-B0000000"}),
    )
    store = ModelStore(empty_project)
    store.save(Model(elements=ELEMENTS, views={view.id: view}))
    assert store.load().model.views[view.id] == view
    text = (empty_project / "model" / "views.toml").read_text("utf-8")
    assert "primary" not in text  # the default is left out


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("boxes", "[]", "`boxes` was removed: views keep no positions"),
        ("instances", "[]", "`instances` was removed from views"),
    ],
)
def test_retired_view_fields_are_refused(
    empty_project: Path, field: str, value: str, message: str
) -> None:
    """Revision 14 (ADR 0027): a view's positions and outlines are gone, with a clear error."""
    (empty_project / "model").mkdir(exist_ok=True)
    (empty_project / "model" / "views.toml").write_text(
        f'[[view]]\nid = "V-00000001"\nname = "root"\n{field} = {value}\n', "utf-8"
    )
    with pytest.raises(LoadError) as raised:
        ModelStore(empty_project).load()
    assert any(message in str(p) for p in raised.value.problems)
