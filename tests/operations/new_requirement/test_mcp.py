"""`new_requirement` as an MCP tool (api.md §4.8, §8)."""

from __future__ import annotations

from pathlib import Path

import jsonschema
from mcp.client import Client

from pernocta.mcpserver.tools import TOOLS_BY_NAME
from tests.support.mcp import call, run, server, tool_text


def test_the_tool(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            requirement = await call(
                client,
                "new_requirement",
                {"title": "Runs are reported", "kind": "functional", "parent": "R-EY9YGQ5V"},
            )
            jsonschema.validate(
                requirement.structured_content,
                TOOLS_BY_NAME["new_requirement"].output_schema(),
            )
            file = requirement.structured_content["file"]
            assert (repo / "pernocta" / file).is_file()
            assert "created requirement R-" in tool_text(requirement)

    run(test)
