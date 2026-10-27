from __future__ import annotations

import dataclasses
from pathlib import Path

from pernocta.model import Element, Interval, Model, NameSet, Port
from pernocta.store import ModelStore
from pernocta.store.files import HEADER


def test_write_then_load_round_trip(empty_project: Path) -> None:
    store = ModelStore(empty_project)
    model = Model(
        elements={
            "E-AAAAAAAA": Element(id="E-AAAAAAAA", name="app", kinds=NameSet.exactly("system"))
        },
        ports={
            "P-AAAAAAAA": Port(
                id="P-AAAAAAAA",
                element="E-AAAAAAAA",
                name="api",
                direction="consumes",
                type=Interval(may='json:{"type":"integer"}', basis="open"),
            )
        },
    )
    changed = store.save(model)
    assert changed == [Path("model/elements.toml"), Path("model/ports.toml")]
    assert store.load().model == model
    text = (empty_project / "model" / "ports.toml").read_text(encoding="utf-8")
    assert text.startswith(HEADER)
    assert 'type = { may = \'json:{"type":"integer"}\', basis = "open" }' in text


def test_save_only_rewrites_changed_files_and_removes_empty_ones(example_copy: Path) -> None:
    store = ModelStore(example_copy)
    model = store.load().model
    renamed = dataclasses.replace(model.elements["E-5F97P994"], name="feature_decoder")
    changed = store.save(
        dataclasses.replace(model, elements={**model.elements, renamed.id: renamed})
    )
    # The decoder's requirement lists it by name, so its generated block follows (RL2).
    assert changed == [
        Path("model/elements.toml"),
        Path("requirements/R-38JSYHRG-nulls-not-coerced.md"),
    ]

    changed = store.save(dataclasses.replace(model, kinds={}))
    assert Path("model/kinds.toml") in changed
    assert not (example_copy / "model" / "kinds.toml").exists()


def test_sharded_storage(example_copy: Path) -> None:
    config = example_copy / "pernocta.toml"
    config.write_text(
        config.read_text(encoding="utf-8") + "\n[model.shards]\nelement = 1\n", encoding="utf-8"
    )
    store = ModelStore(example_copy)
    result = store.load()
    # The records now belong in shards: the single file is reported as non-canonical.
    assert {f.code for f in result.findings} == {"S1"}
    store.save(result.model)
    assert not (example_copy / "model" / "elements.toml").exists()
    shards = sorted(p.name for p in (example_copy / "model" / "elements").iterdir())
    assert shards == [
        "3.toml",
        "4.toml",
        "5.toml",
        "6.toml",
        "8.toml",
        "C.toml",
        "D.toml",
        "T.toml",
        "X.toml",
        "Z.toml",
    ]
    reloaded = store.load()
    assert reloaded.findings == ()
    assert reloaded.model == result.model
