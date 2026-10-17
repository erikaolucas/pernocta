"""The spec's example project (docs/spec/examples/records/) is the first fixture."""

from __future__ import annotations

import re
from pathlib import Path

from conftest import EXAMPLE, REPO

from pernocta.model import UNMODELLED, Interval
from pernocta.store import ModelStore


def test_example_loads_without_findings() -> None:
    result = ModelStore(EXAMPLE).load()
    assert result.findings == ()
    model = result.model
    assert len(model.elements) == 10
    assert len(model.ports) == 16
    assert len(model.connections) == 8
    assert len(model.isolations) == 1
    assert model.path("E-D70BVZM8") == "quakelog.event_store"
    assert model.port_path("P-W4C2CD3J") == "usgs_event_service:results"


def test_example_values() -> None:
    model = ModelStore(EXAMPLE).load().model
    usgs_port = model.ports["P-W4C2CD3J"]
    assert usgs_port.type == Interval(
        must="custom.usgs_events_observed", may="custom.usgs_events_documented", basis="external"
    )
    imports = model.connections["C-P1J5S9FP"]
    assert imports.phase == "load"
    assert imports.carries["provide"].exact == (
        "{python.symbol:pydantic:BaseModel, python.symbol:pydantic:ConfigDict}"
    )
    assert model.elements["E-8JRH24SB"].phases == frozenset({"run"})
    assert model.protocols["custom.usgs_fdsn_event@2"].messages[0].from_role == "client"
    assert usgs_port.affected_by == frozenset({"P-QK3RZN04", UNMODELLED})
    assert model.ports["P-FV6830FG"].affected_by == frozenset()
    assert model.ports["P-CMXG6N28"].affected_by is None
    assert model.isolations["I-4K7Q9MZ2"].kind == "trigger"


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


def test_spec_excerpts_are_verbatim_from_the_example() -> None:
    spec = (REPO / "docs" / "spec" / "record-format.md").read_text(encoding="utf-8")
    example = spec[spec.index("## 4. Example") : spec.index("## 5.")]
    excerpts = re.findall(r"```toml\n(.*?)```", example, flags=re.DOTALL)
    assert excerpts
    files = "\n".join(
        path.read_text(encoding="utf-8") for path in (EXAMPLE / "model").glob("*.toml")
    )
    for excerpt in excerpts:
        assert excerpt in files, excerpt
