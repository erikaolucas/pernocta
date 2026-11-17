"""`packs` and `lock` (api.md §4.6): the packs a project uses, and its lock file."""

from __future__ import annotations

from pernocta import api
from pernocta.operations.packs.work import lock
from pernocta.operations.packs.work import packs as pack_status


def test_packs(example: api.Session) -> None:
    packs = pack_status(example).to_json()["packs"]
    assert [p["id"] for p in packs] == [
        "c4",
        "git",
        "json",
        "mermaid",
        "messaging",
        "pep440",
        "python",
        "semver",
        "sql",
    ]
    assert all(p["current"] and p["locked"] == "0.1.0" for p in packs)
    result = lock(example, api.Actor("person", "tester"))
    assert not result.changed and len(result.locked) == 9
