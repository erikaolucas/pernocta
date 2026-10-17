"""The spec's example project (docs/spec/examples/records/) is the first fixture."""

from __future__ import annotations

from pathlib import Path

from conftest import EXAMPLE

from pernocta.model import Interval
from pernocta.store import ModelStore


def test_example_loads_without_findings() -> None:
    result = ModelStore(EXAMPLE).load()
    assert result.findings == ()
    model = result.model
    assert len(model.elements) == 10
    assert len(model.ports) == 14
    assert len(model.connections) == 7
    assert model.path("E-D70BVZM8") == "quakelog.event_store"
    assert model.port_path("P-W4C2CD3J") == "usgs_event_service:get_query"


def test_example_values() -> None:
    model = ModelStore(EXAMPLE).load().model
    usgs_port = model.ports["P-W4C2CD3J"]
    assert usgs_port.sends == Interval(
        must="custom.usgs_events_observed", may="custom.usgs_events_documented", basis="external"
    )
    imports = model.connections["C-P1J5S9FP"]
    assert imports.phase == "load"
    assert imports.carries["provide"].exact == (
        "{python.symbol:pydantic:BaseModel, python.symbol:pydantic:ConfigDict}"
    )
    assert model.elements["E-8JRH24SB"].phases == frozenset({"run"})
    assert model.protocols["custom.usgs_fdsn_event@2"].messages[0].from_role == "client"


def test_render_reproduces_every_file_byte_for_byte() -> None:
    store = ModelStore(EXAMPLE)
    rendered = store.render(store.load().model)
    on_disk = {
        path.relative_to(EXAMPLE): path.read_text(encoding="utf-8")
        for path in (EXAMPLE / "model").glob("*.toml")
    }
    assert rendered == on_disk


def test_save_of_an_unchanged_model_touches_nothing(example_copy: Path) -> None:
    store = ModelStore(example_copy)
    assert store.save(store.load().model) == []
