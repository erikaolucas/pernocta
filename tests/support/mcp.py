"""The MCP server, through the SDK's own client, as the tests of every slice drive it."""

from __future__ import annotations

import warnings
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import mcp_types as types
from mcp.client import Client

from pernocta import api
from pernocta.api import operations
from pernocta.mcpserver import PernoctaServer
from tests.support import PACKS


def server(root: Path, watch: bool = False, package: str = operations.PACKAGE) -> PernoctaServer:
    """A server on the project in `root`, presenting the operations registered in `package`."""
    return PernoctaServer(api.open_project(root, PACKS), root, watch=watch, package=package)


def run(test: Callable[[], Awaitable[None]]) -> None:
    anyio.run(test)


def call(client: Client, name: str, arguments: dict[str, Any]) -> Awaitable[Any]:
    return client.call_tool(name, arguments)


async def subscribe(client: Client, uri: str) -> None:
    """`resources/subscribe`, deprecated in 2026-07-28 and tested for the clients still on
    earlier protocol versions."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        await client.subscribe_resource(uri)  # pyright: ignore[reportDeprecated]


def tool_text(result: Any) -> str:
    (content,) = result.content
    assert isinstance(content, types.TextContent)
    return content.text


def prompt_text(result: types.GetPromptResult) -> str:
    (said,) = result.messages
    assert said.role == "user" and isinstance(said.content, types.TextContent)
    return said.content.text
