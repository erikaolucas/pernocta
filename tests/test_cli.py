"""The `pernocta` command line (docs/spec/cli.md), through Click's test runner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from conftest import REPO, copy_example

from pernocta.cli import main

PACKS = REPO / "tests" / "packs" / "quakelog"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A copy of the example project, inside a repository, with its packs locked."""
    root = tmp_path / "repo"
    copy_example(root)
    assert _run(root, "pack", "lock").exit_code == 0
    return root


def _run(where: Path, *args: str) -> Result:
    return CliRunner().invoke(
        main, ["-C", str(where), "--packs-dir", str(PACKS), *args], env={"NO_COLOR": "1"}
    )


def test_init_and_check_an_empty_project(tmp_path: Path) -> None:
    created = _run(tmp_path, "init", str(tmp_path))
    assert created.exit_code == 0
    assert "created" in created.stderr
    checked = _run(tmp_path, "check")
    assert (checked.exit_code, checked.stdout) == (0, "no findings\n")
    stats = _run(tmp_path, "check", "--stats")
    assert stats.stdout.splitlines() == [
        "no findings",
        "",
        "records: 0",
        "elements: 0, 0 bound, 0 planned, 0 external",
        "unmapped: 0 files",
        "bound code: 0 lines; no code is bound",
    ]
    again = _run(tmp_path, "init", str(tmp_path))
    assert again.exit_code == 2
    assert "already exists" in again.stderr
    named = _run(tmp_path, "init", str(tmp_path / "other"), "--name", "quakelog")
    assert named.exit_code == 0
    config = (tmp_path / "other" / "pernocta" / "pernocta.toml").read_text(encoding="utf-8")
    assert 'name = "quakelog"' in config


def test_check(repo: Path) -> None:
    result = _run(repo, "check")
    assert result.exit_code == 0  # warnings and info never fail
    lines = result.stdout.splitlines()
    assert lines[-1] == "0 errors, 12 warnings, 9 info"
    assert any(
        line.startswith("pernocta/model/ports.toml:108: warning G6 [P-QK3RZN04.type] ")
        for line in lines
    )
    assert any(line.startswith("json/0.1.0/domains.toml:3: info K11 [json] ") for line in lines)


def test_check_from_a_subdirectory_prints_paths_from_there(repo: Path) -> None:
    sub = repo / "src"
    result = _run(sub, "check", "--select-findings", "G6")
    assert result.stdout.startswith("../pernocta/model/")


def test_check_json_and_filters(repo: Path) -> None:
    result = _run(
        repo,
        "check",
        "--format",
        "json",
        "--select-findings",
        "G6,G9",
        "--select-findings",
        "K13",
        "--ignore-findings",
        "G9",
    )
    data = json.loads(result.stdout)
    assert data["api"] == 0
    assert {f["code"] for f in data["findings"]} == {"G6", "K13"}
    assert data["counts"]["error"] == 0
    scoped = json.loads(_run(repo, "check", "quakelog.sync", "--format", "json").stdout)
    assert {f["location"]["record"] for f in scoped["findings"]} == {
        "C-E1KWA3JN",
        "C-KQBMMYT2",
        "C-Z7X2D8M4",
    }


def test_check_fails_on_errors(repo: Path) -> None:
    elements = repo / "pernocta" / "model" / "elements.toml"
    text = elements.read_text(encoding="utf-8")
    # The USGS service as a container: its template requires a software system (G5).
    text = text.replace(
        'kinds = { exact = ["c4.software_system"] }\nname = "usgs_event_service"',
        'kinds = { exact = ["c4.container"] }\nname = "usgs_event_service"',
    )
    elements.write_text(text, encoding="utf-8")
    result = _run(repo, "check", "--select-findings", "G5")
    assert result.exit_code == 1
    assert "error G5 [E-85SYEMAH.kinds]" in result.stdout
    assert result.stdout.splitlines()[-1] == "1 error, 0 warnings, 0 info"


def test_a_project_that_cant_load(repo: Path) -> None:
    (repo / "pernocta" / "model" / "elements.toml").write_text("not toml [", encoding="utf-8")
    text = _run(repo, "check")
    assert text.exit_code == 2
    assert text.stderr.startswith("pernocta: the project can't be loaded: 1 problem\n")
    as_json = _run(repo, "check", "--format", "json")
    assert as_json.exit_code == 2
    assert json.loads(as_json.stdout)["error"]["type"] == "ProjectLoadError"


def test_no_project(tmp_path: Path) -> None:
    result = _run(tmp_path, "check")
    assert result.exit_code == 2
    assert "no pernocta project in" in result.stderr


def test_show(repo: Path) -> None:
    result = _run(repo, "show", "quakelog.sync")
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert lines[0] == "element quakelog.sync (E-4V92381F)"
    assert "ports:" in lines
    assert any("peer quakelog.fetcher:query (P-4XWX1WD3)" in line for line in lines)
    as_json = json.loads(
        _run(repo, "show", "e-4v92381f", "--format", "json", "--depth", "0").stdout
    )
    assert (as_json["api"], as_json["ref"]["path"], as_json["neighbourhood"]) == (
        0,
        "quakelog.sync",
        {},
    )
    missing = _run(repo, "show", "quakelog.nothing", "--format", "json")
    assert missing.exit_code == 2
    assert json.loads(missing.stdout)["error"] == {
        "type": "UnknownReference",
        "message": "'quakelog.nothing' names nothing: no element 'nothing' in quakelog",
        "ref": "quakelog.nothing",
        "looked_for": "no element 'nothing' in quakelog",
    }


def test_format(repo: Path) -> None:
    assert _run(repo, "format", "--check").exit_code == 0
    ports = repo / "pernocta" / "model" / "ports.toml"
    ports.write_text(ports.read_text("utf-8").replace('name = "results"', 'name  = "results"'))
    checked = _run(repo, "format", "--check")
    assert (checked.exit_code, checked.stdout) == (1, "not canonical: model/ports.toml\n")
    rewritten = _run(repo, "format")
    assert (rewritten.exit_code, rewritten.stdout) == (0, "rewrote: model/ports.toml\n")
    assert _run(repo, "format", "--check").exit_code == 0


def test_packs(repo: Path) -> None:
    listed = _run(repo, "pack", "list")
    assert listed.stdout.splitlines()[0] == ("c4  range *  locked 0.1.0  installed 0.1.0  current")
    as_json = json.loads(_run(repo, "pack", "list", "--format", "json").stdout)
    assert len(as_json["packs"]) == 9
    relocked = _run(repo, "pack", "lock")
    assert relocked.exit_code == 0
    assert "packs.lock unchanged" in relocked.stderr


def test_help_and_version() -> None:
    runner = CliRunner()
    assert "check" in runner.invoke(main, ["--help"]).stdout
    assert "--select-findings" in runner.invoke(main, ["check", "-h"]).stdout
    assert "--select-findings" not in runner.invoke(main, ["show", "-h"]).stdout
    assert "version" in runner.invoke(main, ["--version"]).stdout
