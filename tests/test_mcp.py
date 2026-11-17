"""The MCP server (ADR 0028, api.md §8): tools, prompts, resources and change
notifications, through the SDK's own client, in-process and over stdio."""

from __future__ import annotations

import os
import sys
import warnings
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import jsonschema
import mcp_types as types
import pytest
from conftest import REPO, copy_example, locked
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError

from pernocta import api, text
from pernocta.api.results import counted, counts
from pernocta.mcpserver import PernoctaServer, prompts
from pernocta.mcpserver.tools import TOOLS, TOOLS_BY_NAME
from pernocta.operations import check as check_slice
from pernocta.operations.authoring import work as authoring_work
from pernocta.operations.authoring.work import update
from pernocta.operations.check.work import check
from pernocta.operations.context import text as context_text
from pernocta.operations.context.work import context_for_change
from pernocta.operations.new_requirement.work import new_requirement
from pernocta.operations.show import text as show_text

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
SYNC, DECODER = "pernocta://element/E-4V92381F", "pernocta://element/E-5F97P994"
NAMES = [
    "get",
    "list",
    "check",
    "context_for_change",
    "create",
    "update",
    "remove",
    "use_template",
    "new_requirement",
]
READS = {"get", "list", "check", "context_for_change"}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    copy_example(root)
    locked(api.open_project(root, PACKS))
    return root


def _server(root: Path, watch: bool = False) -> PernoctaServer:
    return PernoctaServer(api.open_project(root, PACKS), root, watch=watch)


def _run(test: Callable[[], Awaitable[None]]) -> None:
    anyio.run(test)


def _call(client: Client, name: str, arguments: dict[str, Any]) -> Awaitable[Any]:
    return client.call_tool(name, arguments)


async def _subscribe(client: Client, uri: str) -> None:
    """`resources/subscribe`, deprecated in 2026-07-28 and tested for the clients still on
    earlier protocol versions."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        await client.subscribe_resource(uri)  # pyright: ignore[reportDeprecated]


def _text(result: Any) -> str:
    (content,) = result.content
    assert isinstance(content, types.TextContent)
    return content.text


# ---- tools


def test_tools_are_listed_with_their_schemas(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            tools = (await client.list_tools()).tools
            assert sorted(t.name for t in tools) == sorted(NAMES)
            for tool in tools:
                assert tool.output_schema is not None
                jsonschema.Draft202012Validator.check_schema(tool.output_schema)
                jsonschema.Draft202012Validator.check_schema(tool.input_schema)
                hints = tool.annotations
                assert hints is not None and hints.read_only_hint == (tool.name in READS)
                assert hints.destructive_hint == (tool.name == "remove")
            assert client.instructions is not None and "`check`" in client.instructions

    _run(test)


def test_get_gives_json_and_the_cli_text(root: Path) -> None:
    async def test() -> None:
        server = _server(root)
        async with Client(server.server) as client:
            result = await _call(client, "get", {"ref": "quakelog.sync"})
            assert not result.is_error
            jsonschema.validate(result.structured_content, TOOLS_BY_NAME["get"].output_schema())
            assert result.structured_content["ref"]["id"] == "E-4V92381F"
            session = api.open_project(root, PACKS)
            expected = show_text.get_lines(
                session.get("quakelog.sync"), text.plain_findings(session.dir, root)
            )
            assert _text(result) == "\n".join(expected)
            assert _text(result).startswith("element quakelog.sync (E-4V92381F)")
            alone = await _call(client, "get", {"ref": "T-5WQX2E9N", "depth": 0})
            assert alone.structured_content["neighbourhood"] == {}

    _run(test)


def test_list_and_check(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            found = await _call(client, "list", {"record_type": "element", "query": "SYNC"})
            assert [i["path"] for i in found.structured_content["items"]] == ["quakelog.sync"]
            assert _text(found) == "quakelog.sync (E-4V92381F)"
            requirements = await _call(client, "list", {"record_type": "requirement"})
            assert "R-EY9YGQ5V: " in _text(requirements)
            paged = await _call(client, "list", {"record_type": "element", "limit": 3})
            assert _text(paged).endswith(f"more from {paged.structured_content['next']}")
            checked = await _call(client, "check", {})
            assert checked.structured_content["counts"] == {"error": 0, "warning": 12, "info": 9}
            assert _text(checked).endswith("0 errors, 12 warnings, 9 info")
            scoped = await _call(client, "check", {"refs": ["quakelog.sync"], "select": ["G9"]})
            assert {f["code"] for f in scoped.structured_content["findings"]} <= {"G9"}
            sized = await _call(client, "check", {"select": ["G9"], "stats": True})
            assert sized.structured_content["stats"]["records"]["element"] > 0
            assert "records per thousand lines" in _text(sized)
            for tool in TOOLS:
                schema = tool.output_schema()
                if tool.name == "list":
                    jsonschema.validate(found.structured_content, schema)
                if tool.name == "check":
                    jsonschema.validate(checked.structured_content, schema)
                    jsonschema.validate(sized.structured_content, schema)

    _run(test)


def test_errors_are_tool_results_an_agent_can_read(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            missing = await _call(client, "get", {"ref": "quakelog.nothing"})
            assert missing.is_error
            assert _text(missing).startswith("UnknownReference: ")
            for arguments, message in (
                ({"ref": "quakelog", "depth": -1}, "`depth` is 0 or more"),
                ({"ref": "quakelog", "colour": "red"}, "get takes ref, depth, not colour"),
                ({}, "get needs ref"),
            ):
                bad = await _call(client, "get", arguments)
                assert bad.is_error and message in _text(bad)
            wrong = await _call(client, "list", {"record_type": "widget"})
            assert wrong.is_error and "`record_type` is one of" in _text(wrong)
        # A project that stops loading: every tool says why, with each problem.
        (root / "pernocta" / "model" / "elements.toml").write_text("not toml [", "utf-8")
        async with Client(_server(root).server) as client:
            broken = await _call(client, "check", {})
            assert broken.is_error
            lines = _text(broken).splitlines()
            assert lines[0].startswith("ProjectLoadError: ")
            assert lines[1].startswith("  model/elements.toml")

    _run(test)


def test_context_for_change(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            result = await _call(client, "context_for_change", {"ref": "quakelog.sync"})
            assert not result.is_error, _text(result)
            schema = TOOLS_BY_NAME["context_for_change"].output_schema()
            jsonschema.validate(result.structured_content, schema)
            session = api.open_project(root, PACKS)
            expected = context_text.context_lines(
                context_for_change(session, "quakelog.sync"),
                text.plain_findings(session.dir, root),
                session.dir,
                root,
            )
            assert _text(result) == "\n".join(expected)
            assert "pernocta/requirements/R-EY9YGQ5V-fetch-window.md" in _text(result)
            cut = await _call(client, "context_for_change", {"ref": "view:context", "limit": 4000})
            assert cut.structured_content["size"] <= 4000
            assert "omitted, to stay within 4000 characters:" in _text(cut)
            small = await _call(client, "context_for_change", {"ref": "quakelog", "limit": 10})
            assert small.is_error and "`limit` is 2000 or more" in _text(small)

    _run(test)


# ---- prompts


def _message(result: types.GetPromptResult) -> str:
    (message,) = result.messages
    assert message.role == "user" and isinstance(message.content, types.TextContent)
    return message.content.text


def test_prompts_are_listed(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            listed = (await client.list_prompts()).prompts
            assert [p.name for p in listed] == ["review_drift", "scope_change"]
            arguments = {p.name: [(a.name, a.required) for a in p.arguments or ()] for p in listed}
            assert arguments == {
                "scope_change": [("ref", True), ("task", False)],
                "review_drift": [("scope", False)],
            }

    _run(test)


def test_scope_change_carries_the_context(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            given = await client.get_prompt(
                "scope_change", {"ref": "quakelog.sync", "task": "retry failed fetches"}
            )
            message = _message(given)
            assert "The task: retry failed fetches" in message
            assert '`refs` ["quakelog.sync"]' in message
            session = api.open_project(root, PACKS)
            context = context_text.context_lines(
                context_for_change(session, "quakelog.sync"),
                text.plain_findings(session.dir, root),
                session.dir,
                root,
            )
            assert "```\n" + "\n".join(context) + "\n```" in message
            untold = _message(await client.get_prompt("scope_change", {"ref": "R-EY9YGQ5V"}))
            assert "ask them if they haven't" in untold
            assert "context for requirement R-EY9YGQ5V" in untold

    _run(test)


def test_review_drift_lists_the_findings_most_severe_first(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            scoped = _message(
                await client.get_prompt(
                    "review_drift", {"scope": "quakelog.sync, quakelog.fetcher"}
                )
            )
            assert "within `quakelog.sync`, `quakelog.fetcher`" in scoped
            session = api.open_project(root, PACKS)
            found = check(session, ["quakelog.sync", "quakelog.fetcher"]).findings
            line = text.plain_findings(session.dir, root)
            listed = [x for x in scoped.splitlines() if x.startswith("pernocta/")]
            assert sorted(listed) == sorted(line(f) for f in found)
            severities = [x.split(": ", 1)[1].split()[0] for x in listed]
            assert severities == sorted(severities, key=["error", "warning", "info"].index)
            assert counted(counts(found)) in scoped
            everything = _message(await client.get_prompt("review_drift"))
            assert " within " not in everything.splitlines()[0] and "K13" in everything
            quiet = _message(await client.get_prompt("review_drift", {"scope": "kind:trigger"}))
            assert quiet.startswith("pernocta reports no findings within `kind:trigger`")

    _run(test)


def test_review_drift_stays_bounded(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_slice, "FINDINGS_LIMIT", 600)
    session = api.open_project(root, PACKS)
    every = len(check(session).findings)
    message = prompts.PROMPTS_BY_NAME["review_drift"].text(
        session, {}, text.plain_findings(session.dir, root), root
    )
    listed = [x for x in message.splitlines() if ": error " in x or ": warning " in x]
    left = every - len(listed)
    assert 0 < len(listed) < every
    assert f"{left} more findings are left out, to stay within 600 characters" in message


def test_prompt_errors(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            with pytest.raises(MCPError, match="`scope_change` needs ref"):
                await client.get_prompt("scope_change", {"task": "anything"})
            with pytest.raises(MCPError, match="`review_drift` takes no argument ref"):
                await client.get_prompt("review_drift", {"ref": "quakelog"})
            with pytest.raises(MCPError, match="no prompt 'nothing'"):
                await client.get_prompt("nothing")
            with pytest.raises(MCPError) as unknown:
                await client.get_prompt("scope_change", {"ref": "quakelog.nothing"})
            assert unknown.value.error.data["error"]["type"] == "UnknownReference"

    _run(test)


# ---- writes


def test_create_update_and_remove(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            created = await _call(
                client,
                "create",
                {
                    "record_type": "element",
                    "fields": {"name": "parser", "parent": "quakelog"},
                    "model": "claude-test",
                },
            )
            assert not created.is_error, _text(created)
            jsonschema.validate(created.structured_content, TOOLS_BY_NAME["create"].output_schema())
            (ref,) = created.structured_content["created"]
            assert ref["path"] == "quakelog.parser"
            lines = _text(created).splitlines()
            assert lines[0] == f"created element quakelog.parser ({ref['id']})"
            assert "wrote model/elements.toml" in lines
            # An element's lifecycle is what the agent gives, and unstated otherwise.
            got = await _call(client, "get", {"ref": ref["id"], "depth": 0})
            assert "lifecycle_status" not in got.structured_content["record"]
            chosen = await _call(
                client,
                "create",
                {
                    "record_type": "element",
                    "fields": {"name": "lexer", "parent": "quakelog", "lifecycle_status": "design"},
                },
            )
            lexer = chosen.structured_content["created"][0]["id"]
            port = await _call(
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
            updated = await _call(
                client,
                "update",
                {"ref": "quakelog.parser", "set": {"lifecycle_status": "implementation"}},
            )
            assert _text(updated).startswith(f"updated element quakelog.parser ({ref['id']})")
            got = await _call(client, "get", {"ref": lexer, "depth": 0})
            assert got.structured_content["record"]["lifecycle_status"] == "design"
            removed = await _call(client, "remove", {"ref": "quakelog.parser"})
            kinds = [r["record_type"] for r in removed.structured_content["removed"]]
            assert kinds == ["element", "port"]
            # Refusals are tool errors, with each problem on a line.
            refused = await _call(client, "remove", {"ref": "quakelog"})
            assert refused.is_error
            first, *problems = _text(refused).splitlines()
            assert first.startswith("InvalidChange: ") and problems
            assert all(p.startswith("  model/") for p in problems)
            bad = await _call(
                client, "create", {"record_type": "element", "fields": {"name": "Not Snake"}}
            )
            assert bad.is_error and "snake_case" in _text(bad)

    _run(test)


def test_templates_and_requirements(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            used = await _call(
                client,
                "use_template",
                {"template": "custom:call", "parent": "quakelog", "assign": {"caller": "decoder"}},
            )
            assert used.is_error and "UnknownReference" in _text(used)  # `decoder` isn't a path
            used = await _call(
                client,
                "use_template",
                {
                    "template": "custom:call",
                    "parent": "quakelog",
                    "assign": {"caller": "quakelog.decoder"},
                    "lifecycle_status": "proposed",
                },
            )
            assert not used.is_error, _text(used)
            created = used.structured_content["created"]
            assert created[0]["record_type"] == "instance"
            callee = next(r for r in created if r["record_type"] == "element")
            assert callee["path"] == "quakelog.callee"
            got = await _call(client, "get", {"ref": callee["id"], "depth": 0})
            assert got.structured_content["record"]["lifecycle_status"] == "proposed"
            requirement = await _call(
                client,
                "new_requirement",
                {"title": "Runs are reported", "kind": "functional", "parent": "R-EY9YGQ5V"},
            )
            jsonschema.validate(
                requirement.structured_content,
                TOOLS_BY_NAME["new_requirement"].output_schema(),
            )
            file = requirement.structured_content["file"]
            assert (root / "pernocta" / file).is_file()
            assert "created requirement R-" in _text(requirement)

    _run(test)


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


def test_a_write_tells_followers_at_once(root: Path) -> None:
    """A write is a revision at once: followers hear of it without waiting for the watcher."""
    received: list[str] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        if isinstance(message, types.ResourceUpdatedNotification):
            received.append(message.params.uri)

    quakelog = "pernocta://element/E-8JRH24SB"

    async def test() -> None:
        async with Client(_server(root).server, mode="legacy", message_handler=handler) as client:
            await _subscribe(client, quakelog)
            await _call(
                client,
                "create",
                {"record_type": "element", "fields": {"name": "x", "parent": "quakelog"}},
            )
            with anyio.fail_after(5):
                while not received:
                    await anyio.sleep(0.01)
        assert received == [quakelog]  # a new child changes its parent's neighbourhood

    _run(test)


# ---- resources


def test_resources(root: Path) -> None:
    async def test() -> None:
        async with Client(_server(root).server) as client:
            listed = {r.uri: r for r in (await client.list_resources()).resources}
            assert "pernocta://findings" in listed
            assert listed["pernocta://requirement/R-EY9YGQ5V"].mime_type == "text/markdown"
            assert "pernocta://view/V-ZGK2HC7T" in listed
            templates = (await client.list_resource_templates()).resource_templates
            assert "pernocta://instance/{id}" in {t.uri_template for t in templates}
            element = (await client.read_resource(SYNC)).contents[0]
            assert isinstance(element, types.TextResourceContents)
            assert '"path": "quakelog.sync"' in element.text
            requirement = await client.read_resource("pernocta://requirement/R-EY9YGQ5V")
            assert requirement.contents[0].mime_type == "text/markdown"
            with pytest.raises(MCPError, match="UnknownReference"):
                await client.read_resource("pernocta://element/E-ZZZZZZZZ")

    _run(test)


# ---- change notifications


def _touch_sync(root: Path) -> None:
    """Another writer (a person, or the CLI) changes sync, and nothing near decoder."""
    update(api.open_project(root, PACKS), "quakelog.sync", {"lifecycle_status": "design"})


def test_resources_subscribed_the_earlier_way_are_followed(root: Path) -> None:
    """`resources/subscribe` (protocol versions before 2026-07-28): after a revision, a
    notification for each followed resource whose content changed, and the list's change."""
    received: list[types.ServerNotification | Exception] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        received.append(message)

    async def test() -> None:
        server = _server(root)
        async with Client(server.server, mode="legacy", message_handler=handler) as client:
            await _subscribe(client, SYNC)
            await _subscribe(client, DECODER)
            await server.refresh()  # nothing changed: nothing said
            _touch_sync(root)
            await server.refresh()
            new_requirement(api.open_project(root, PACKS), "Report runs", "functional")
            await server.refresh()
            with anyio.fail_after(5):
                while len(received) < 2:
                    await anyio.sleep(0.01)
        updated = [
            m.params.uri for m in received if isinstance(m, types.ResourceUpdatedNotification)
        ]
        assert updated == [SYNC]
        assert any(isinstance(m, types.ResourceListChangedNotification) for m in received)

    _run(test)


def test_resources_followed_through_a_listen_stream(root: Path) -> None:
    """`subscriptions/listen` (2026-07-28): the stream carries what changed."""

    async def test() -> None:
        server = _server(root)
        async with (
            Client(server.server) as client,
            client.listen(resource_subscriptions=[SYNC, DECODER]) as stream,
        ):
            _touch_sync(root)
            await server.refresh()
            with anyio.fail_after(5):
                event = await anext(aiter(stream))
            assert getattr(event, "uri", None) == SYNC

    _run(test)


def test_the_server_watches_the_files(root: Path) -> None:
    """With watching on, a hand edit to a requirement reaches a follower on its own."""
    received: list[str] = []

    async def handler(message: types.ServerNotification | Exception) -> None:
        if isinstance(message, types.ResourceUpdatedNotification):
            received.append(message.params.uri)

    uri = "pernocta://requirement/R-EY9YGQ5V"

    async def test() -> None:
        server = _server(root, watch=True)
        async with Client(server.server, mode="legacy", message_handler=handler) as client:
            await _subscribe(client, uri)
            await anyio.sleep(0.3)  # the watcher has started
            path = next((root / "pernocta" / "requirements").glob("R-EY9YGQ5V-*.md"))
            path.write_text(path.read_text("utf-8") + "\nA new paragraph.\n", "utf-8")
            with anyio.fail_after(10):
                while not received:
                    await anyio.sleep(0.05)
        assert received == [uri]

    _run(test)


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
            assert sorted(t.name for t in (await client.list_tools()).tools) == sorted(NAMES)
            assert len((await client.list_prompts()).prompts) == 2
            result = await _call(client, "get", {"ref": "quakelog.sync", "depth": 0})
            assert result.structured_content["ref"]["path"] == "quakelog.sync"

    _run(test)
