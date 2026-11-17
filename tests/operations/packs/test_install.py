"""Installing packs (api.md §4.12, cli.md §5.5)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from pernocta import api, format_version
from pernocta.cli import main
from pernocta.operations.packs.install import install_pack
from pernocta.operations.packs.work import lock
from pernocta.registry.lock import tree_hash
from tests.support import REPO

PYTHON = REPO / "packs" / "python" / "0.1.0"


def test_install_then_use(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    result = install_pack(PYTHON, packs)
    assert (result.id, result.version, result.already) == ("python", "0.1.0", False)
    assert result.path == packs / "python" / "0.1.0"
    assert tree_hash(result.path) == tree_hash(PYTHON) == result.hash
    assert not list(result.path.rglob("__pycache__"))
    assert install_pack(PYTHON, packs).already

    api.init(tmp_path / "repo")
    config = tmp_path / "repo" / "pernocta" / "pernocta.toml"
    config.write_text(config.read_text("utf-8").replace("[packs]\n", '[packs]\npython = "*"\n'))
    session = api.open_project(tmp_path / "repo", packs)
    assert [(e.id, e.version) for e in lock(session, api.Actor("person", "t")).locked] == [
        ("python", "0.1.0")
    ]


def test_a_different_pack_under_the_same_version(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    install_pack(PYTHON, packs)
    changed = tmp_path / "changed"
    shutil.copytree(PYTHON, changed)
    (changed / "pack.toml").write_text(
        (changed / "pack.toml").read_text("utf-8").replace('title = "Python"', 'title = "Py"')
    )
    with pytest.raises(api.AlreadyExists):
        install_pack(changed, packs)
    replaced = install_pack(changed, packs, force=True)
    assert replaced.replaced and tree_hash(replaced.path) == tree_hash(changed)
    assert sorted(p.name for p in (packs / "python").iterdir()) == ["0.1.0"]


def test_what_is_refused(tmp_path: Path) -> None:
    with pytest.raises(api.UsageError, match="isn't a pack"):
        install_pack(tmp_path, tmp_path / "packs")
    broken = tmp_path / "broken"
    shutil.copytree(PYTHON, broken)
    (broken / "pack.toml").write_text(format_version.LINE, "utf-8")
    with pytest.raises(api.InvalidChange, match="can't be loaded"):
        install_pack(broken, tmp_path / "packs")
    forbidden = tmp_path / "forbidden"
    shutil.copytree(PYTHON, forbidden)
    code = forbidden / "code" / "python_code.py"
    code.write_text("import socket\n" + code.read_text("utf-8"), "utf-8")
    with pytest.raises(api.InvalidChange, match="code") as refused:
        install_pack(forbidden, tmp_path / "packs")
    assert "socket" in refused.value.problems[0].message
    assert not (tmp_path / "packs" / "python").exists()


def test_the_command(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    args = ["--packs-dir", str(packs), "pack", "install"]
    first = CliRunner().invoke(main, [*args, str(PYTHON)], env={"NO_COLOR": "1"})
    assert first.exit_code == 0, first.output
    assert first.stdout.startswith("installed python 0.1.0 in ")
    assert "means trusting it" in first.stderr
    again = CliRunner().invoke(main, [*args, str(PYTHON), "--format", "json"])
    assert json.loads(again.stdout)["already"] is True
    missing = CliRunner().invoke(main, [*args, str(tmp_path)])
    assert missing.exit_code == 2
