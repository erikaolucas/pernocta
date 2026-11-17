"""`pernocta init` (cli.md §5.1): a new, empty project."""

from __future__ import annotations

from pathlib import Path

from pernocta import api
from tests.support.cli import run


def test_init(tmp_path: Path) -> None:
    created = run(tmp_path, "init", str(tmp_path))
    assert created.exit_code == 0
    assert "created" in created.stderr
    assert api.open_project(tmp_path).load().findings == ()
    again = run(tmp_path, "init", str(tmp_path))
    assert again.exit_code == 2
    assert "already exists" in again.stderr
    named = run(tmp_path, "init", str(tmp_path / "other"), "--name", "quakelog")
    assert named.exit_code == 0
    config = (tmp_path / "other" / "pernocta" / "pernocta.toml").read_text(encoding="utf-8")
    assert 'name = "quakelog"' in config
