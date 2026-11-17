"""`pernocta pack list` and `pernocta pack lock` (cli.md)."""

from __future__ import annotations

import json
from pathlib import Path

from tests.support.cli import run


def test_packs(repo: Path) -> None:
    listed = run(repo, "pack", "list")
    assert listed.stdout.splitlines()[0] == ("c4  range *  locked 0.1.0  installed 0.1.0  current")
    as_json = json.loads(run(repo, "pack", "list", "--format", "json").stdout)
    assert len(as_json["packs"]) == 9
    relocked = run(repo, "pack", "lock")
    assert relocked.exit_code == 0
    assert "packs.lock unchanged" in relocked.stderr
