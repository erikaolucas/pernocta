"""The spec's example project (docs/spec/examples/records/) is the first fixture."""

from __future__ import annotations

import re
from pathlib import Path

from pernocta.model import UNMODELLED, Instance, Interval, Model, NameSet, TemplateEntry
from pernocta.store import ModelStore
from tests.support import EXAMPLE, REPO


def test_example_loads_without_findings() -> None:
    result = ModelStore(EXAMPLE).load()
    assert result.findings == ()
    model = result.model
    assert len(model.elements) == 10
    assert len(model.instances) == 4  # one per call, and one for USGS
    assert len(model.ports) == 16
    assert len(model.connections) == 8
    assert len(model.invariants) == 1
    templates = result.templates
    assert (len(templates.elements), len(templates.ports), len(templates.connections)) == (4, 6, 3)
    assert templates.templates() == ("call", "usgs_fdsn_event")
    assert templates.path("E-6Q2CA7KX") == "call.caller"
    assert model.path("E-D70BVZM8") == "quakelog.event_store"
    assert model.path("E-4V92381F") == "quakelog.sync"
    assert model.port_path("P-W4C2CD3J") == "usgs_event_service:results"


def test_example_values() -> None:
    model = ModelStore(EXAMPLE).load().model
    usgs_port = model.ports["P-W4C2CD3J"]
    assert usgs_port.type == Interval(
        must="custom.usgs_events_observed", may="custom.usgs_events_documented", basis="external"
    )
    imports = model.connections["C-P1J5S9FP"]
    assert imports.phase == "load"
    assert imports.templates == frozenset()  # no import template until a Python pack exists
    assert imports.type.exact == (
        "{python.symbol:pydantic:BaseModel, python.symbol:pydantic:ConfigDict}"
    )
    assert model.elements["E-8JRH24SB"].phases == frozenset({"run"})
    exchange = "T-5WQX2E9N"
    assert model.instances[exchange] == Instance(exchange, "custom:usgs_fdsn_event")
    assert model.connections["C-G315S0ZT"].templates == {
        TemplateEntry("custom:C-9T4FD3RG", exchange)
    }
    assert model.elements["E-4V92381F"].templates == {
        TemplateEntry("custom:E-6Q2CA7KY", "T-3MCS7Q1A"),  # the callee of cli's call
        TemplateEntry("custom:E-6Q2CA7KX", "T-3MCS7Q1B"),  # the caller to fetcher
        TemplateEntry("custom:E-6Q2CA7KX", "T-3MCS7Q1C"),  # the caller to event_store
    }
    assert usgs_port.affected_by == {"data": frozenset({"P-QK3RZN04", UNMODELLED})}
    assert model.ports["P-FV6830FG"].affected_by == {"data": frozenset()}
    assert model.ports["P-CMXG6N28"].affected_by == {}
    invariant = model.invariants["I-4K7Q9MZ2"]
    assert (invariant.kind, invariant.shape) == ("trigger", "no_path")
    assert model.ports["P-W4C2CD3J"].kinds == NameSet.exactly("data")
    assert result_kinds_of(model) == {"data", "trigger"}


def test_render_reproduces_every_file_byte_for_byte() -> None:
    store = ModelStore(EXAMPLE)
    loaded = store.load()
    rendered = store.render(loaded.model, templates=loaded.templates)
    on_disk = {
        path.relative_to(EXAMPLE): path.read_text(encoding="utf-8")
        for directory in ("model", "templates")
        for path in (EXAMPLE / directory).rglob("*.toml")
    }
    assert rendered == on_disk


def test_save_of_an_unchanged_model_touches_nothing(example_copy: Path) -> None:
    store = ModelStore(example_copy)
    assert store.save(store.load().model) == []


def test_spec_excerpts_are_verbatim_from_the_example() -> None:
    spec = (REPO / "docs" / "spec" / "record-format.md").read_text(encoding="utf-8")
    sections = (("## 4. Example", "## 5."), ("### 3.5 Templates", "### 3.6 `kind`"))
    excerpts = [
        excerpt
        for start, end in sections
        for excerpt in re.findall(
            r"```toml\n(.*?)```", spec[spec.index(start) : spec.index(end)], flags=re.DOTALL
        )
    ]
    assert len(excerpts) == 8
    files = "\n".join(
        path.read_text(encoding="utf-8")
        for directory in ("model", "templates")
        for path in (EXAMPLE / directory).rglob("*.toml")
    )
    for excerpt in excerpts:
        assert excerpt in files, excerpt


def result_kinds_of(model: Model) -> set[str]:
    """Every connection kind the example uses."""
    return {k for c in model.connections.values() for k in c.kinds.must}
