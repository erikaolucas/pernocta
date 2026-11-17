"""`get` and `list` as MCP tools (api.md §4.3, §4.4, §8): JSON, and the text `pernocta show`
prints."""

from __future__ import annotations

from pathlib import Path

import jsonschema
from mcp.client import Client

from pernocta import api, text
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.operations.show import text as show_text
from tests.support import PACKS, commit_all
from tests.support.mcp import call, run, server, tool_text


def test_get_gives_json_and_the_cli_text(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            result = await call(client, "get", {"ref": "quakelog.sync"})
            assert not result.is_error
            jsonschema.validate(result.structured_content, TOOLS_BY_NAME["get"].output_schema())
            assert result.structured_content["ref"]["id"] == "E-4V92381F"
            session = api.open_project(repo, PACKS)
            expected = show_text.get_lines(
                session.get("quakelog.sync"), text.plain_findings(session.dir, repo)
            )
            assert tool_text(result) == "\n".join(expected)
            assert tool_text(result).startswith("element quakelog.sync (E-4V92381F)")
            alone = await call(client, "get", {"ref": "T-5WQX2E9N", "depth": 0})
            assert alone.structured_content["neighbourhood"] == {}
            first = commit_all(repo, "first")
            then = await call(client, "get", {"ref": "quakelog.sync@HEAD"})
            jsonschema.validate(then.structured_content, TOOLS_BY_NAME["get"].output_schema())
            assert then.structured_content["revision"] == {"rev": "HEAD", "commit": first}
            assert tool_text(then).startswith("element quakelog.sync (E-4V92381F) at HEAD (")

    run(test)


def test_list(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            found = await call(client, "list", {"record_type": "element", "query": "SYNC"})
            assert [i["path"] for i in found.structured_content["items"]] == ["quakelog.sync"]
            assert tool_text(found) == "quakelog.sync (E-4V92381F)"
            jsonschema.validate(found.structured_content, TOOLS_BY_NAME["list"].output_schema())
            requirements = await call(client, "list", {"record_type": "requirement"})
            assert "R-EY9YGQ5V: " in tool_text(requirements)
            paged = await call(client, "list", {"record_type": "element", "limit": 3})
            assert tool_text(paged).endswith(f"more from {paged.structured_content['next']}")

    run(test)


def test_errors(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            missing = await call(client, "get", {"ref": "quakelog.nothing"})
            assert missing.is_error
            assert tool_text(missing).startswith("UnknownReference: ")
            for arguments, said in (
                ({"ref": "quakelog", "depth": -1}, "`depth` is 0 or more"),
                ({"ref": "quakelog", "colour": "red"}, "get takes ref, depth, not colour"),
                ({}, "get needs ref"),
            ):
                bad = await call(client, "get", arguments)
                assert bad.is_error and said in tool_text(bad)
            wrong = await call(client, "list", {"record_type": "widget"})
            assert wrong.is_error and "`record_type` is one of" in tool_text(wrong)

    run(test)
