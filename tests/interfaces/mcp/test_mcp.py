"""The MCP server (ADR 0028, api.md §8): tools and prompts from what is registered,
resources and change notifications, through the SDK's own client, in-process and over
stdio. Tools and prompts are the sample operations' (`tests.support.sample_operations`),
so these tests need none of pernocta's operation slices."""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path

import anyio
import jsonschema
import mcp_types as types
import pytest
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError

from pernocta import api
from pernocta.api import operations
from pernocta.mcpserver import resources
from pernocta.mcpserver.prompts import PROMPTS
from pernocta.mcpserver.resources import RESOURCES
from pernocta.mcpserver.tools import TOOLS_BY_NAME
from pernocta.requirements import new_file_text
from tests.support import PACKS, SAMPLE, example_session
from tests.support.mcp import call, prompt_text, run, server, subscribe, tool_text
from tests.support.records import add

ELEMENTS, PORTS = "pernocta://count/element", "pernocta://count/port"
SAMPLE_RESOURCES = operations.resources(SAMPLE)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    example_session(root)
    return root


# ---- tools


def test_tools_are_listed_with_their_schemas(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            tools = (await client.list_tools()).tools
            assert [t.name for t in tools] == ["count", "echo", "retitle"]
            count = tools[0]
            assert count.output_schema is not None and count.output_schema["title"] == (
                "CountResult"
            )
            assert count.input_schema["required"] == ["record_type"]
            hints = count.annotations
            assert hints is not None and hints.read_only_hint and not hints.destructive_hint
            assert client.instructions is not None and "`check`" in client.instructions
        # pernocta's own: every tool registered, each with valid schemas.
        async with Client(server(root).server) as client:
            tools = (await client.list_tools()).tools
            assert sorted(t.name for t in tools) == sorted(TOOLS_BY_NAME)
            for tool in tools:
                assert tool.output_schema is not None
                jsonschema.Draft202012Validator.check_schema(tool.output_schema)
                jsonschema.Draft202012Validator.check_schema(tool.input_schema)

    run(test)


def test_a_tool_gives_json_and_text(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            counted = await call(client, "count", {"record_type": "element"})
            assert not counted.is_error
            assert counted.structured_content == {
                "api": api.API_VERSION,
                "record_type": "element",
                "count": 10,
            }
            assert tool_text(counted) == "10 elements"
            said = await call(
                client,
                "echo",
                {"words": ["hi"]},
            )
            assert said.structured_content["by"] == "agent"

    run(test)


def test_errors_are_tool_results_an_agent_can_read(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            for name, arguments, said in (
                ("echo", {"times": 0}, "`times` is 1 or more"),
                ("echo", {"shout": True}, "echo takes words, times, loud, not shout"),
                ("count", {}, "count needs record_type"),
            ):
                bad = await call(client, name, arguments)
                assert bad.is_error and said in tool_text(bad)
            wrong = await call(client, "count", {"record_type": "widget"})
            assert wrong.is_error and tool_text(wrong).startswith("UsageError: ")
        # A project that stops loading: every tool says why, with each problem.
        (root / "pernocta" / "model" / "elements.toml").write_text("not toml [", "utf-8")
        async with Client(server(root, package=SAMPLE).server) as client:
            broken = await call(client, "count", {"record_type": "element"})
            assert broken.is_error
            lines = tool_text(broken).splitlines()
            assert lines[0].startswith("ProjectLoadError: ")
            assert lines[1].startswith("  model/elements.toml")

    run(test)


# ---- prompts


def test_prompts_are_listed_and_given(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            listed = (await client.list_prompts()).prompts
            assert [p.name for p in listed] == ["tally"]
            assert [(a.name, a.required) for a in listed[0].arguments or ()] == [
                ("record_type", True)
            ]
            given = await client.get_prompt("tally", {"record_type": "element"})
            assert prompt_text(given) == "Say that there are 10 elements."
        async with Client(server(root).server) as client:
            listed = (await client.list_prompts()).prompts
            assert [p.name for p in listed] == [p.name for p in PROMPTS]

    run(test)


def test_prompt_errors(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            with pytest.raises(MCPError, match="`tally` needs record_type"):
                await client.get_prompt("tally", {})
            with pytest.raises(MCPError, match="`tally` takes no argument ref"):
                await client.get_prompt("tally", {"record_type": "element", "ref": "quakelog"})
            with pytest.raises(MCPError, match="no prompt 'nothing'"):
                await client.get_prompt("nothing")
            with pytest.raises(MCPError) as unknown:
                await client.get_prompt("tally", {"record_type": "widget"})
            assert unknown.value.error.data["error"]["type"] == "UsageError"

    run(test)


# ---- resources


def test_resources(root: Path) -> None:
    async def test() -> None:
        async with Client(server(root, package=SAMPLE).server) as client:
            listed = (await client.list_resources()).resources
            assert (listed[0].uri, listed[0].title, listed[0].mime_type) == (
                "pernocta://title/R-38JSYHRG",
                "Missing values are stored as NULL, never coerced",
                "text/plain",
            )
            assert {r.uri.split("/")[2] for r in listed} == {"title"}
            templates = (await client.list_resource_templates()).resource_templates
            assert [t.uri_template for t in templates] == [
                "pernocta://count/{record_type}",
                "pernocta://title/{id}",
            ]
            (count,) = (await client.read_resource("pernocta://count/element")).contents
            assert isinstance(count, types.TextResourceContents)
            assert (count.text, count.mime_type) == ("10", "text/plain")
            with pytest.raises(MCPError, match="no pernocta resource has that URI"):
                await client.read_resource("pernocta://element/E-4V92381F")
            with pytest.raises(MCPError, match="UsageError"):
                await client.read_resource("pernocta://count/widget")

    run(test)


def test_other_forms(root: Path) -> None:
    session = api.open_project(root, PACKS)
    uri = "pernocta://title/R-EY9YGQ5V"
    read = functools.partial(resources.read, session, uri, resources=SAMPLE_RESOURCES)
    assert read().text == "Fetch all events in a time window into the local database"
    assert read("text/x-shouted").text.startswith("FETCH ALL EVENTS")
    with pytest.raises(api.UsageError, match=f"{uri} is read as text/plain, not text/html"):
        read("text/html")


# ---- change notifications


def _add_element(root: Path) -> None:
    """Another writer (a person, or the CLI) adds an element, and no port."""
    add(api.open_project(root, PACKS), "element", {"name": "extra", "parent": "quakelog"})


def _add_requirement(root: Path) -> None:
    """A person adds a requirement file."""
    text = new_file_text("R-AAAAAAAA", "Report runs", "functional", None)
    (root / "pernocta" / "requirements" / "R-AAAAAAAA-report-runs.md").write_text(text, "utf-8")


def test_resources_subscribed_the_earlier_way_are_followed(root: Path) -> None:
    """`resources/subscribe` (protocol versions before 2026-07-28): after a revision, a
    notification for each followed resource whose content changed, and the list's change."""
    received: list[types.ServerNotification | Exception] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        received.append(message)

    async def test() -> None:
        followed = server(root, package=SAMPLE)
        async with Client(followed.server, mode="legacy", message_handler=handler) as client:
            await subscribe(client, ELEMENTS)
            await subscribe(client, PORTS)
            await followed.refresh()  # nothing changed: nothing said
            _add_element(root)
            await followed.refresh()
            _add_requirement(root)
            await followed.refresh()
            with anyio.fail_after(5):
                while len(received) < 2:
                    await anyio.sleep(0.01)
        updated = [
            m.params.uri for m in received if isinstance(m, types.ResourceUpdatedNotification)
        ]
        assert updated == [ELEMENTS]
        assert any(isinstance(m, types.ResourceListChangedNotification) for m in received)

    run(test)


def test_resources_followed_through_a_listen_stream(root: Path) -> None:
    """`subscriptions/listen` (2026-07-28): the stream carries what changed."""

    async def test() -> None:
        followed = server(root, package=SAMPLE)
        async with (
            Client(followed.server) as client,
            client.listen(resource_subscriptions=[ELEMENTS, PORTS]) as stream,
        ):
            _add_element(root)
            await followed.refresh()
            with anyio.fail_after(5):
                event = await anext(aiter(stream))
            assert getattr(event, "uri", None) == ELEMENTS

    run(test)


def test_a_write_tells_followers_at_once(root: Path) -> None:
    """A write is a revision at once: followers hear of it without waiting for the watcher."""
    received: list[str] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        if isinstance(message, types.ResourceUpdatedNotification):
            received.append(message.params.uri)

    uri = "pernocta://title/R-EY9YGQ5V"

    async def test() -> None:
        async with Client(
            server(root, package=SAMPLE).server, mode="legacy", message_handler=handler
        ) as client:
            await subscribe(client, uri)
            await call(client, "retitle", {"id": "R-EY9YGQ5V", "title": "Fetch every event"})
            with anyio.fail_after(5):
                while not received:
                    await anyio.sleep(0.01)
        assert received == [uri]

    run(test)


def test_the_server_watches_the_files(root: Path) -> None:
    """With watching on, a hand edit to a requirement reaches a follower on its own."""
    received: list[str] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        if isinstance(message, types.ResourceUpdatedNotification):
            received.append(message.params.uri)

    uri = "pernocta://title/R-EY9YGQ5V"

    async def test() -> None:
        async with Client(
            server(root, watch=True, package=SAMPLE).server,
            mode="legacy",
            message_handler=handler,
        ) as client:
            await subscribe(client, uri)
            await anyio.sleep(0.3)  # the watcher has started
            path = next((root / "pernocta" / "requirements").glob("R-EY9YGQ5V-*.md"))
            text = path.read_text("utf-8")
            path.write_text(text.replace("title: Fetch all", "title: Fetch every"), "utf-8")
            with anyio.fail_after(10):
                while not received:
                    await anyio.sleep(0.05)
        assert received == [uri]

    run(test)


# ---- over stdio


def test_pernocta_mcp_over_stdio(root: Path) -> None:
    """The real command, as a host starts it: in the project, talking over stdin and stdout."""
    command = Path(sys.executable).parent / "pernocta"
    parameters = StdioServerParameters(
        command=str(command),
        args=["mcp"],
        cwd=str(root),
        env={**os.environ, "PERNOCTA_PACKS_DIR": str(PACKS)},
    )

    async def test() -> None:
        async with Client(parameters, mode="legacy") as client:
            tools = (await client.list_tools()).tools
            assert sorted(t.name for t in tools) == sorted(TOOLS_BY_NAME)
            assert len((await client.list_prompts()).prompts) == len(PROMPTS)
            templates = (await client.list_resource_templates()).resource_templates
            assert len(templates) == len([r for r in RESOURCES if r.template])

    run(test)
