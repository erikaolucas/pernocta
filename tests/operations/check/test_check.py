"""`check` (api.md §4.2): every finding, scoped and filtered."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import api
from pernocta.operations.check.work import check


def test_check_scopes_and_filters(example: api.Session) -> None:
    everything = check(example)
    assert not everything.failed
    assert everything.to_json()["counts"] == {"error": 0, "warning": 12, "info": 9}
    scoped = check(example, ["quakelog.sync"])
    assert {f.location.record for f in scoped.findings} == {
        "C-E1KWA3JN",
        "C-KQBMMYT2",
        "C-Z7X2D8M4",
    }
    assert {f.code for f in check(example, select={"G6"}).findings} == {"G6"}
    assert "K11" not in {f.code for f in check(example, ignore={"K11", "K13"}).findings}


def test_a_project_that_cant_load(tmp_path: Path) -> None:
    api.init(tmp_path)
    (tmp_path / "pernocta" / "model" / "elements.toml").write_text("not toml [", "utf-8")
    with pytest.raises(api.ProjectLoadError) as raised:
        check(api.open_project(tmp_path))
    error = raised.value.to_json()["error"]
    assert error["type"] == "ProjectLoadError"
    assert error["problems"][0]["location"]["file"] == "model/elements.toml"
