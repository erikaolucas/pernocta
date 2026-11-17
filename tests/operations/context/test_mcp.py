"""`context_for_change` as an MCP tool, and the prompt `scope_change` (api.md §4.16, §8,
ADR 0028)."""

from __future__ import annotations

from pathlib import Path

import jsonschema
import pytest
from mcp.client import Client
from mcp.shared.exceptions import MCPError

from pernocta import api, text
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.operations.context import text as context_text
from pernocta.operations.context.work import context_for_change
from tests.support import PACKS
from tests.support.mcp import call, prompt_text, run, server, tool_text


def test_context_for_change(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            result = await call(client, "context_for_change", {"ref": "quakelog.sync"})
            assert not result.is_error, tool_text(result)
            schema = TOOLS_BY_NAME["context_for_change"].output_schema()
            jsonschema.validate(result.structured_content, schema)
            session = api.open_project(repo, PACKS)
            expected = context_text.context_lines(
                context_for_change(session, "quakelog.sync"),
                text.plain_findings(session.dir, repo),
                session.dir,
                repo,
            )
            assert tool_text(result) == "\n".join(expected)
            assert "pernocta/requirements/R-EY9YGQ5V-fetch-window.md" in tool_text(result)
            cut = await call(client, "context_for_change", {"ref": "view:context", "limit": 4000})
            assert cut.structured_content["size"] <= 4000
            assert "omitted, to stay within 4000 characters:" in tool_text(cut)
            small = await call(client, "context_for_change", {"ref": "quakelog", "limit": 10})
            assert small.is_error and "`limit` is 2000 or more" in tool_text(small)

    run(test)


def test_scope_change_carries_the_context(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            given = await client.get_prompt(
                "scope_change", {"ref": "quakelog.sync", "task": "retry failed fetches"}
            )
            message = prompt_text(given)
            assert "The task: retry failed fetches" in message
            assert '`refs` ["quakelog.sync"]' in message
            session = api.open_project(repo, PACKS)
            context = context_text.context_lines(
                context_for_change(session, "quakelog.sync"),
                text.plain_findings(session.dir, repo),
                session.dir,
                repo,
            )
            assert "```\n" + "\n".join(context) + "\n```" in message
            untold = prompt_text(await client.get_prompt("scope_change", {"ref": "R-EY9YGQ5V"}))
            assert "ask them if they haven't" in untold
            assert "context for requirement R-EY9YGQ5V" in untold

    run(test)


def test_prompt_arguments(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            listed = {p.name: p for p in (await client.list_prompts()).prompts}
            arguments = listed["scope_change"].arguments or []
            assert [(a.name, a.required) for a in arguments] == [("ref", True), ("task", False)]
            with pytest.raises(MCPError, match="`scope_change` needs ref"):
                await client.get_prompt("scope_change", {"task": "anything"})
            with pytest.raises(MCPError) as unknown:
                await client.get_prompt("scope_change", {"ref": "quakelog.nothing"})
            assert unknown.value.error.data["error"]["type"] == "UnknownReference"

    run(test)
