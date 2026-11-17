"""`pernocta diff` and the MCP tool `diff` (ADR 0029): two states of the project compared."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from mcp.client import Client

from pernocta import api, text
from pernocta.api.operations import definitions
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.operations.diff import text as diff_text
from pernocta.operations.diff.work import diff
from tests.support import PACKS, commit_all
from tests.support.cli import run
from tests.support.mcp import call, server, tool_text
from tests.support.mcp import run as run_async
from tests.support.records import change


@pytest.fixture
def history(repo: Path) -> tuple[str, str]:
    """Two commits of the example, the second describing `quakelog.sync`; then the working
    tree says it is implemented."""
    session = api.open_project(repo, PACKS)
    first = commit_all(repo, "first")
    change(session, "quakelog.sync", description="Keeps the catalogue current.")
    second = commit_all(repo, "second")
    change(session, "quakelog.sync", lifecycle_status="implementation")
    return first, second


def _changed(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("  changed ")]


def test_revisions_and_the_working_tree(repo: Path, history: tuple[str, str]) -> None:
    first, second = history
    now = run(repo, "diff")
    assert now.exit_code == 0
    assert now.stdout.splitlines()[0] == f"from HEAD ({second[:12]}) to the working tree"
    assert _changed(now.stdout) == [
        "  changed  element quakelog.sync (E-4V92381F): lifecycle_status"
    ]
    assert "  quakelog.sync: unstated → implementation" in now.stdout.splitlines()
    between = run(repo, "diff", "HEAD~1", "HEAD")
    assert between.stdout.splitlines()[0] == (f"from HEAD~1 ({first[:12]}) to HEAD ({second[:12]})")
    assert _changed(between.stdout) == [
        "  changed  element quakelog.sync (E-4V92381F): description"
    ]
    assert _changed(run(repo, "diff", first).stdout) == [
        "  changed  element quakelog.sync (E-4V92381F): lifecycle_status, description"
    ]
    assert run(repo, "diff", "HEAD", "HEAD").stdout.splitlines()[1:] == ["nothing changed"]
    missing = run(repo, "diff", "nothing")
    assert missing.exit_code == 2 and "'nothing' names no commit" in missing.output


def test_json(repo: Path, history: tuple[str, str]) -> None:
    _, second = history
    data = json.loads(run(repo, "diff", "--format", "json").stdout)
    jsonschema.validate(data, {"$defs": dict(definitions()), "$ref": "#/$defs/DiffResult"})
    assert data["base"] == {"rev": "HEAD", "commit": second} and data["head"] is None
    [changed] = data["comparison"]["records"]["changed"]
    assert changed["fields"] == [
        {"field": "lifecycle_status", "before": None, "after": "implementation"}
    ]


def test_the_tool(repo: Path, history: tuple[str, str]) -> None:
    first, second = history

    async def test() -> None:
        async with Client(server(repo).server) as client:
            now = await call(client, "diff", {})
            assert not now.is_error
            schema = TOOLS_BY_NAME["diff"].output_schema()
            jsonschema.validate(now.structured_content, schema)
            session = api.open_project(repo, PACKS)
            expected = diff_text.diff_lines(diff(session), text.plain_findings(session.dir, repo))
            assert tool_text(now) == "\n".join(expected)
            between = await call(client, "diff", {"base": first, "head": second})
            assert between.structured_content["head"] == {"rev": second, "commit": second}
            wrong = await call(client, "diff", {"base": "nothing"})
            assert wrong.is_error

    run_async(test)
