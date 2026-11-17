"""`check` as an MCP tool, and the prompt `review_drift` (api.md §4.2, §8, ADR 0028)."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import mcp_types as types
import pytest
from mcp.client import Client
from mcp.shared.exceptions import MCPError

from pernocta import api, text
from pernocta.api.results import counted, counts
from pernocta.mcpserver import prompts
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.operations import check as check_slice
from pernocta.operations.check.work import check
from tests.support import PACKS
from tests.support.mcp import call, prompt_text, run, server, tool_text


def test_the_tool(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            checked = await call(client, "check", {})
            assert checked.structured_content["counts"] == {"error": 0, "warning": 12, "info": 9}
            assert tool_text(checked).endswith("0 errors, 12 warnings, 9 info")
            scoped = await call(client, "check", {"refs": ["quakelog.sync"], "select": ["G9"]})
            assert {f["code"] for f in scoped.structured_content["findings"]} <= {"G9"}
            sized = await call(client, "check", {"select": ["G9"], "stats": True})
            assert sized.structured_content["stats"]["records"]["element"] > 0
            assert "records per thousand lines" in tool_text(sized)
            schema = TOOLS_BY_NAME["check"].output_schema()
            jsonschema.validate(checked.structured_content, schema)
            jsonschema.validate(sized.structured_content, schema)

    run(test)


def test_review_drift_lists_the_findings_most_severe_first(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            scoped = prompt_text(
                await client.get_prompt(
                    "review_drift", {"scope": "quakelog.sync, quakelog.fetcher"}
                )
            )
            assert "within `quakelog.sync`, `quakelog.fetcher`" in scoped
            session = api.open_project(repo, PACKS)
            found = check(session, ["quakelog.sync", "quakelog.fetcher"]).findings
            line = text.plain_findings(session.dir, repo)
            listed = [x for x in scoped.splitlines() if x.startswith("pernocta/")]
            assert sorted(listed) == sorted(line(f) for f in found)
            severities = [x.split(": ", 1)[1].split()[0] for x in listed]
            assert severities == sorted(severities, key=["error", "warning", "info"].index)
            assert counted(counts(found)) in scoped
            everything = prompt_text(await client.get_prompt("review_drift"))
            assert " within " not in everything.splitlines()[0] and "K13" in everything
            quiet = prompt_text(await client.get_prompt("review_drift", {"scope": "kind:trigger"}))
            assert quiet.startswith("pernocta reports no findings within `kind:trigger`")

    run(test)


def test_review_drift_stays_bounded(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_slice, "FINDINGS_LIMIT", 600)
    session = api.open_project(repo, PACKS)
    every = len(check(session).findings)
    message = prompts.PROMPTS_BY_NAME["review_drift"].text(
        session, {}, text.plain_findings(session.dir, repo), repo
    )
    listed = [x for x in message.splitlines() if ": error " in x or ": warning " in x]
    left = every - len(listed)
    assert 0 < len(listed) < every
    assert f"{left} more findings are left out, to stay within 600 characters" in message


def test_prompt_arguments(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            listed = {p.name: p for p in (await client.list_prompts()).prompts}
            arguments = listed["review_drift"].arguments or []
            assert [(a.name, a.required) for a in arguments] == [("scope", False)]
            with pytest.raises(MCPError, match="`review_drift` takes no argument ref"):
                await client.get_prompt("review_drift", {"ref": "quakelog"})

    run(test)


def test_the_findings_resource(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            listed = {r.uri: r for r in (await client.list_resources()).resources}
            assert listed["pernocta://findings"].mime_type == "application/json"
            (content,) = (await client.read_resource("pernocta://findings")).contents
            assert isinstance(content, types.TextResourceContents)
            found = json.loads(content.text)
            assert found["counts"] == {"error": 0, "warning": 12, "info": 9}

    run(test)
