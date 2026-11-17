"""The write tools (api.md §4.9, §4.10, §8): `create`, `update`, `remove` and `use_template`,
as an agent calls them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anyio
import jsonschema
import mcp_types as types
import pytest
from mcp.client import Client

from pernocta import api
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.operations.authoring import work as authoring_work
from tests.support import PACKS
from tests.support.mcp import call, run, server, subscribe, tool_text


def _record(repo: Path, ref: str) -> dict[str, object]:
    """A record as the core reads it now, not through the `get` tool (`show`'s)."""
    return api.open_project(repo, PACKS).get(ref, depth=0).record


def test_create_update_and_remove(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            created = await call(
                client,
                "create",
                {
                    "record_type": "element",
                    "fields": {"name": "parser", "parent": "quakelog"},
                    "model": "claude-test",
                },
            )
            assert not created.is_error, tool_text(created)
            jsonschema.validate(created.structured_content, TOOLS_BY_NAME["create"].output_schema())
            (ref,) = created.structured_content["created"]
            assert ref["path"] == "quakelog.parser"
            lines = tool_text(created).splitlines()
            assert lines[0] == f"created element quakelog.parser ({ref['id']})"
            assert "wrote model/elements.toml" in lines
            # An element's lifecycle is what the agent gives, and unstated otherwise.
            got = _record(repo, ref["id"])
            assert "lifecycle_status" not in got
            chosen = await call(
                client,
                "create",
                {
                    "record_type": "element",
                    "fields": {"name": "lexer", "parent": "quakelog", "lifecycle_status": "design"},
                },
            )
            lexer = chosen.structured_content["created"][0]["id"]
            port = await call(
                client,
                "create",
                {
                    "record_type": "port",
                    "fields": {
                        "element": "quakelog.parser",
                        "name": "text",
                        "direction": "consumes",
                    },
                },
            )
            assert port.structured_content["created"][0]["path"] == "quakelog.parser:text"
            updated = await call(
                client,
                "update",
                {"ref": "quakelog.parser", "set": {"lifecycle_status": "implementation"}},
            )
            assert tool_text(updated).startswith(f"updated element quakelog.parser ({ref['id']})")
            got = _record(repo, lexer)
            assert got["lifecycle_status"] == "design"
            removed = await call(client, "remove", {"ref": "quakelog.parser"})
            kinds = [r["record_type"] for r in removed.structured_content["removed"]]
            assert kinds == ["element", "port"]
            # Refusals are tool errors, with each problem on a line.
            refused = await call(client, "remove", {"ref": "quakelog"})
            assert refused.is_error
            first, *problems = tool_text(refused).splitlines()
            assert first.startswith("InvalidChange: ") and problems
            assert all(p.startswith("  model/") for p in problems)
            bad = await call(
                client, "create", {"record_type": "element", "fields": {"name": "Not Snake"}}
            )
            assert bad.is_error and "snake_case" in tool_text(bad)

    run(test)


def test_use_template(repo: Path) -> None:
    async def test() -> None:
        async with Client(server(repo).server) as client:
            used = await call(
                client,
                "use_template",
                {"template": "custom:call", "parent": "quakelog", "assign": {"caller": "decoder"}},
            )
            assert used.is_error and "UnknownReference" in tool_text(used)  # `decoder` isn't a path
            used = await call(
                client,
                "use_template",
                {
                    "template": "custom:call",
                    "parent": "quakelog",
                    "assign": {"caller": "quakelog.decoder"},
                    "lifecycle_status": "proposed",
                },
            )
            assert not used.is_error, tool_text(used)
            created = used.structured_content["created"]
            assert created[0]["record_type"] == "instance"
            callee = next(r for r in created if r["record_type"] == "element")
            assert callee["path"] == "quakelog.callee"
            got = _record(repo, callee["id"])
            assert got["lifecycle_status"] == "proposed"

    run(test)


def test_writes_are_the_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    """The actor is the client's name and the model the agent gives (ADR 0028 §1)."""
    seen: list[api.Actor] = []

    class Recording:
        dir = Path("pernocta")  # where the tool's invocation runs: its parent

    def create(session: object, *args: Any) -> Any:
        seen.append(args[3])

    monkeypatch.setattr(authoring_work, "create", create)

    tool = TOOLS_BY_NAME["create"]
    arguments = {"record_type": "view", "fields": {"name": "v"}, "model": "claude-test"}
    tool.call(Recording(), arguments, "claude-code")  # type: ignore[arg-type]
    tool.call(Recording(), {"record_type": "view", "fields": {"name": "w"}})  # type: ignore[arg-type]
    assert seen == [
        api.Actor("agent", "claude-code", "claude-test"),
        api.Actor("agent", "unknown", None),
    ]


def test_a_write_tells_followers_at_once(repo: Path) -> None:
    """A write is a revision at once: followers hear of it without waiting for the watcher."""
    received: list[str] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        if isinstance(message, types.ResourceUpdatedNotification):
            received.append(message.params.uri)

    quakelog = "pernocta://element/E-8JRH24SB"

    async def test() -> None:
        async with Client(server(repo).server, mode="legacy", message_handler=handler) as client:
            await subscribe(client, quakelog)
            await call(
                client,
                "create",
                {"record_type": "element", "fields": {"name": "x", "parent": "quakelog"}},
            )
            with anyio.fail_after(5):
                while not received:
                    await anyio.sleep(0.01)
        assert received == [quakelog]  # a new child changes its parent's neighbourhood

    run(test)
