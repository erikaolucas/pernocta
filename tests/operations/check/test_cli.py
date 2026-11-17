"""`pernocta check` (cli.md §5.2): findings as text and JSON, scoped and filtered, and the exit
code."""

from __future__ import annotations

import json
from pathlib import Path

from pernocta import api
from tests.support.cli import run


def test_an_empty_project(tmp_path: Path) -> None:
    api.init(tmp_path)
    checked = run(tmp_path, "check")
    assert (checked.exit_code, checked.stdout) == (0, "no findings\n")
    stats = run(tmp_path, "check", "--stats")
    assert stats.stdout.splitlines() == [
        "no findings",
        "",
        "records: 0",
        "elements: 0, 0 bound, 0 planned, 0 external",
        "unmapped: 0 files",
        "bound code: 0 lines; no code is bound",
        "coupling: no elements",
    ]


def test_check(repo: Path) -> None:
    result = run(repo, "check")
    assert result.exit_code == 0  # warnings and info never fail
    lines = result.stdout.splitlines()
    assert lines[-1] == "0 errors, 12 warnings, 9 info"
    assert any(
        line.startswith("pernocta/model/ports.toml:110: warning G6 [P-QK3RZN04.type] ")
        for line in lines
    )
    assert any(line.startswith("json/0.1.0/domains.toml:5: info K11 [json] ") for line in lines)


def test_check_from_a_subdirectory_prints_paths_from_there(repo: Path) -> None:
    sub = repo / "src"
    result = run(sub, "check", "--select-findings", "G6")
    assert result.stdout.startswith("../pernocta/model/")


def test_check_json_and_filters(repo: Path) -> None:
    result = run(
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
    assert data["api"] == "0.1.0"
    assert {f["code"] for f in data["findings"]} == {"G6", "K13"}
    assert data["counts"]["error"] == 0
    scoped = json.loads(run(repo, "check", "quakelog.sync", "--format", "json").stdout)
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
    result = run(repo, "check", "--select-findings", "G5")
    assert result.exit_code == 1
    assert "error G5 [E-85SYEMAH.kinds]" in result.stdout
    assert result.stdout.splitlines()[-1] == "1 error, 0 warnings, 0 info"
