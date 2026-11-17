"""`pernocta show` (cli.md): a record and its neighbourhood, as text and JSON."""

from __future__ import annotations

import json
from pathlib import Path

from tests.support import commit_all
from tests.support.cli import run


def test_show(repo: Path) -> None:
    result = run(repo, "show", "quakelog.sync")
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert lines[0] == "element quakelog.sync (E-4V92381F)"
    assert "ports:" in lines
    assert any("peer quakelog.fetcher:query (P-4XWX1WD3)" in line for line in lines)
    as_json = json.loads(run(repo, "show", "e-4v92381f", "--format", "json", "--depth", "0").stdout)
    assert (as_json["api"], as_json["ref"]["path"], as_json["neighbourhood"]) == (
        "0.1.0",
        "quakelog.sync",
        {},
    )
    missing = run(repo, "show", "quakelog.nothing", "--format", "json")
    assert missing.exit_code == 2
    assert json.loads(missing.stdout)["error"] == {
        "type": "UnknownReference",
        "message": "'quakelog.nothing' names nothing: no element 'nothing' in quakelog",
        "ref": "quakelog.nothing",
        "looked_for": "no element 'nothing' in quakelog",
    }


def test_a_kind(repo: Path) -> None:
    result = run(repo, "show", "kind:c4.component")
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("kind c4.component")
    assert "refined_by:" in result.stdout


def test_show_at_a_revision(repo: Path) -> None:
    first = commit_all(repo, "first")
    result = run(repo, "show", "quakelog.sync@HEAD")
    assert result.exit_code == 0
    assert result.stdout.splitlines()[0] == (
        f"element quakelog.sync (E-4V92381F) at HEAD ({first[:12]})"
    )
    as_json = json.loads(
        run(repo, "show", "quakelog.sync@main", "--format", "json", "--depth", "0").stdout
    )
    assert as_json["revision"] == {"rev": "main", "commit": first}
    missing = run(repo, "show", "quakelog.sync@nothing")
    assert missing.exit_code == 2 and "'nothing' names no commit" in missing.output
