"""The example project end to end (slice 1 step 4g): files, packs, lock, registry, every check.

`tests/packs/quakelog/` holds data-only stand-ins for the packs the example lists, so its
kinds and abstract types resolve; their domains have no code, so domain values (JSON,
Python symbols, versions) stay unknown (K11). Then quakelog-shaped mistakes are made, one
at a time, and each must be found.
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import EXAMPLE, REPO

from pernocta.model import Connection, Model, NameSet, Port
from pernocta.project import ProjectResult, load_project, lock_packs
from pernocta.store import ModelStore, Severity

PACKS = REPO / "tests" / "packs" / "quakelog"
SYNC, STORE_CALL = "E-4V92381F", "E-3MCS7Q1C"
DATABASE, CLI, USGS = "E-X83MCHW3", "E-C1T3GKQ2", "E-85SYEMAH"


@pytest.fixture
def example(tmp_path: Path) -> Path:
    copy = tmp_path / "pernocta"
    shutil.copytree(EXAMPLE, copy)
    lock_packs(copy, PACKS)
    return copy


def _load(project: Path, change: Callable[[Model], Model] | None = None) -> ProjectResult:
    if change is not None:
        store = ModelStore(project)
        loaded = store.load()
        store.save(change(loaded.model), loaded.templates)
    return load_project(project, PACKS)


def _summary(result: ProjectResult) -> list[tuple[str, str, str]]:
    return [(f.code, f.severity, str(f.location)) for f in result.findings]


def test_the_example_project(example: Path) -> None:
    result = _load(example)
    # Every listed pack resolves and is locked; only git and mermaid go unused (K13).
    assert {p.manifest.id for p in result.packs} == set(result.project.config.packs)
    assert [c for c, _, _ in _summary(result) if c in ("K2", "K9")] == []
    # Nothing is wrong, and nothing definite: what remains is unknown or undecided.
    assert [f for f in result.findings if f.severity is Severity.ERROR] == []
    assert {c for c, _, _ in _summary(result)} == {"G6", "G9", "K11", "K13"}
    # The instances follow their templates, and the invariant holds.
    assert [f for f in result.findings if f.code[0] == "M" or f.code in ("G5", "G7", "G8")] == []
    assert [f for f in result.findings if f.code == "G10"] == []
    # The four G6 findings are types the model leaves open or a JSON value whose relation to
    # an abstract type only the json pack's code could decide.
    assert sorted(loc for c, _, loc in _summary(result) if c == "G6") == [
        "model/connections.toml:10 [C-2CVHS08P].type",
        "model/connections.toml:29 [C-G315S0ZT].type",
        "model/ports.toml:108 [P-QK3RZN04].type",
        "model/ports.toml:135 [P-VJ1KW5V5].type",
    ]


def test_loading_is_deterministic(example: Path) -> None:
    assert _load(example).findings == _load(example).findings


def test_the_service_must_be_a_software_system(example: Path) -> None:
    def container(model: Model) -> Model:
        usgs = dataclasses.replace(model.elements[USGS], kinds=NameSet.exactly("c4.container"))
        return dataclasses.replace(model, elements={**model.elements, USGS: usgs})

    # With the c4 pack, a container is definitely not a software system: an error.
    found = [(f.code, f.severity, f.message) for f in _load(example, container).findings]
    assert (
        "G5",
        Severity.ERROR,
        "lacks kind 'c4.software_system', which element server (custom:E-9T4FD3RD) requires",
    ) in found


def test_an_instance_missing_its_caller(example: Path) -> None:
    def forget(model: Model) -> Model:
        sync = model.elements[SYNC]
        entries = frozenset(e for e in sync.templates if e.root != STORE_CALL)
        parents = sync.parents - {STORE_CALL}
        sync = dataclasses.replace(sync, templates=entries, parents=parents)
        return dataclasses.replace(model, elements={**model.elements, SYNC: sync})

    result = _load(example, forget)
    [missing] = [f for f in result.findings if f.code == "M2"]
    assert missing.severity is Severity.WARNING
    assert missing.message == (
        "instance of element call (custom:E-6Q2CA7KW) is incomplete: no image of element "
        "caller (custom:E-6Q2CA7KX)"
    )


def test_the_database_must_not_drive_the_cli(example: Path) -> None:
    # R: the database never causes the CLI to act (I-4K7Q9MZ2). Give it a way to.
    def notify(model: Model) -> Model:
        out = Port("P-NTFY0001", DATABASE, "notify", "produces", kinds=NameSet.exactly("trigger"))
        into = Port("P-NTFY0002", CLI, "alerts", "consumes", kinds=NameSet.exactly("trigger"))
        wire = Connection("C-NTFY0001", out.id, into.id, kinds=NameSet.exactly("trigger"))
        return dataclasses.replace(
            model,
            ports={**model.ports, out.id: out, into.id: into},
            connections={**model.connections, wire.id: wire},
        )

    [violated] = [f for f in _load(example, notify).findings if f.code == "G10"]
    assert (violated.severity, violated.message) == (
        Severity.ERROR,
        "is violated along kind 'trigger': quakelog.database:notify → quakelog.cli:alerts",
    )


def test_a_call_that_doesnt_trigger(example: Path) -> None:
    # The call template's connection must at least trigger the callee.
    def data_only(model: Model) -> Model:
        call = model.connections["C-Z7X2D8M4"]
        call = dataclasses.replace(call, kinds=NameSet.exactly("data"))
        return dataclasses.replace(model, connections={**model.connections, call.id: call})

    found = {(f.code, f.severity) for f in _load(example, data_only).findings}
    assert ("G5", Severity.ERROR) in found  # against its template
    assert ("G1", Severity.ERROR) in found  # against its ports, which take part in triggers
