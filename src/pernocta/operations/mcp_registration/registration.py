"""Registering the MCP server with an agent host (ADR 0028 §3, cli.md §5.10): what
`pernocta mcp register` writes, following P5's detect, propose, apply, verify and remove.

- **`.mcp.json`** gains a `pernocta` server, `pernocta mcp`, beside any others. An entry
  already there is left as it is, since a person may have changed its command.
- **An instructions section** for agents goes in `CLAUDE.md`, else `AGENTS.md`, else a new
  `CLAUDE.md`, between markers, so it can be found again, brought up to date and removed.

`plan` reads and writes nothing; `apply` writes a plan once shown, refusing if a file
changed since; `verify` starts the registered command and lists its tools. Nothing here
touches source code.
"""

from __future__ import annotations

import difflib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import anyio

from pernocta.api.errors import UsageError

MCP_JSON = ".mcp.json"
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
SERVER_NAME = "pernocta"
SERVER: dict[str, Any] = {"command": "pernocta", "args": ["mcp"]}
BEGIN = "<!-- pernocta:begin (written by `pernocta mcp register`) -->"
MARK = "<!-- pernocta:begin"  # how a section is found, whatever wrote its first line
END = "<!-- pernocta:end -->"
SECTION = f"""\
{BEGIN}
## pernocta

This repository's intended structure is modelled with pernocta, in `pernocta/`: elements,
their ports and the connections between them, invariants, and the requirements each element
satisfies, bound to the code. The `pernocta` MCP server serves it.

- Before changing code, call `context_for_change` on the element the code belongs to, or on
  the requirement the change serves: it links the requirements, states the invariants, and
  lists the ports and neighbours the change must keep working.
- After changing code or structure, call `check`, and fix or explain the findings the change
  added.
- Change files under `pernocta/model/` and `pernocta/templates/` only through the tools
  (`create`, `update`, `remove`, `use_template`). Requirement files in
  `pernocta/requirements/` are Markdown, edited by hand.
- Give elements you add a `lifecycle_status`: `implementation` for code that exists,
  `proposed` for an element you suggest, for a person to accept.
{END}
"""
VERIFY_SECONDS = 30

type Action = Literal["create", "update", "delete", "unchanged"]


@dataclass(frozen=True)
class Change:
    """One file: what is done to it and why, with its text before and after."""

    path: str  # relative to the directory
    action: Action
    reason: str
    before: str | None
    after: str | None

    def diff(self) -> list[str]:
        """A unified diff of the change; empty when nothing changes."""
        if self.action == "unchanged":
            return []
        return [
            line.rstrip("\n")
            for line in difflib.unified_diff(
                (self.before or "").splitlines(keepends=True),
                (self.after or "").splitlines(keepends=True),
                "/dev/null" if self.before is None else f"a/{self.path}",
                "/dev/null" if self.after is None else f"b/{self.path}",
            )
        ]


@dataclass(frozen=True)
class Plan:
    directory: Path
    remove: bool
    changes: tuple[Change, ...]
    notes: tuple[str, ...]  # what the person should know: a command not on PATH, say

    @property
    def writes(self) -> tuple[Change, ...]:
        return tuple(c for c in self.changes if c.action != "unchanged")


def plan(directory: Path, *, remove: bool = False) -> Plan:
    """What registering (or, with `remove`, unregistering) would change in `directory`."""
    changes = (_mcp_json(directory, remove), *_instructions(directory, remove))
    notes: list[str] = []
    if not remove and shutil.which(str(SERVER["command"])) is None:
        notes.append(
            "`pernocta` isn't on PATH here. The host starts `pernocta mcp`, so install it "
            "where the host can find it (`uv tool install`, `pipx install`), or change the "
            f"command in {MCP_JSON}."
        )
    return Plan(directory, remove, changes, tuple(notes))


def apply(shown: Plan) -> list[str]:
    """Write a plan that was shown; returns the paths written or deleted. Refuses, writing
    nothing, if any file is no longer as it was when the plan was made."""
    for change in shown.writes:
        if _read(shown.directory / change.path) != change.before:
            raise UsageError(f"{change.path} changed after it was shown: run the command again")
    done: list[str] = []
    for change in shown.writes:
        path = shown.directory / change.path
        if change.after is None:
            path.unlink()
        else:
            temporary = path.with_name(f".{path.name}.tmp")
            temporary.write_text(change.after, encoding="utf-8")
            os.replace(temporary, path)
        done.append(change.path)
    return done


# ---- .mcp.json


def _mcp_json(directory: Path, remove: bool) -> Change:
    before = _read(directory / MCP_JSON)
    if before is None:
        if remove:
            return Change(MCP_JSON, "unchanged", "there is none", None, None)
        after = _dump({"mcpServers": {SERVER_NAME: SERVER}})
        return Change(MCP_JSON, "create", "registers the pernocta server", None, after)
    config, servers = _servers(before)
    if remove:
        if SERVER_NAME not in servers:
            return Change(MCP_JSON, "unchanged", "pernocta isn't registered", before, before)
        del servers[SERVER_NAME]
        if not servers and set(config) == {"mcpServers"}:
            return Change(MCP_JSON, "delete", "pernocta was its only server", before, None)
        return Change(MCP_JSON, "update", "removes the pernocta server", before, _dump(config))
    if SERVER_NAME in servers:
        return Change(MCP_JSON, "unchanged", "pernocta is registered already", before, before)
    servers[SERVER_NAME] = SERVER
    return Change(MCP_JSON, "update", "adds the pernocta server", before, _dump(config))


def _servers(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        config: object = json.loads(text)
    except json.JSONDecodeError as error:
        raise UsageError(f"{MCP_JSON} isn't valid JSON ({error}): fix it first") from error
    if not isinstance(config, dict):
        raise UsageError(f"{MCP_JSON} isn't a JSON object: fix it first")
    table = cast(dict[str, Any], config)
    servers: object = table.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise UsageError(f"`mcpServers` in {MCP_JSON} isn't an object: fix it first")
    return table, cast(dict[str, Any], servers)


def _dump(config: dict[str, Any]) -> str:
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def entry(directory: Path) -> dict[str, Any] | None:
    """The pernocta server registered in `directory`'s `.mcp.json`, if there is one."""
    text = _read(directory / MCP_JSON)
    if text is None:
        return None
    server = _servers(text)[1].get(SERVER_NAME)
    return cast(dict[str, Any], server) if isinstance(server, dict) else None


# ---- the instructions section


def _instructions(directory: Path, remove: bool) -> list[Change]:
    texts = {name: _read(directory / name) for name in INSTRUCTION_FILES}
    marked = [name for name, text in texts.items() if text is not None and MARK in text]
    if remove:
        if not marked:
            first = INSTRUCTION_FILES[0]
            text = texts[first]
            return [Change(first, "unchanged", "it has no pernocta section", text, text)]
        return [_without(name, cast(str, texts[name])) for name in marked]
    if marked:
        return [_updated(name, cast(str, texts[name])) for name in marked]
    name = next((n for n in INSTRUCTION_FILES if texts[n] is not None), INSTRUCTION_FILES[0])
    before = texts[name]
    if before is None:
        return [Change(name, "create", "tells agents what pernocta is for", None, SECTION)]
    if not before.strip():
        return [Change(name, "update", "adds a section on pernocta", before, SECTION)]
    # After one blank line, so that removing the section gives the file back as it was.
    after = before + ("\n" if before.endswith("\n") else "\n\n") + SECTION
    return [Change(name, "update", "adds a section on pernocta at the end", before, after)]


def _span(name: str, text: str) -> tuple[int, int]:
    """Where the section is: from its first marker to the end of the line of its last."""
    start = text.index(MARK)
    end = text.find(END, start)
    if end < 0:
        raise UsageError(f"{name} has the start of pernocta's section but not its end: fix it")
    end += len(END)
    if text.startswith("\n", end):
        end += 1
    return start, end


def _updated(name: str, text: str) -> Change:
    start, end = _span(name, text)
    after = text[:start] + SECTION + text[end:]
    if after == text:
        return Change(name, "unchanged", "its pernocta section is up to date", text, text)
    return Change(name, "update", "brings its pernocta section up to date", text, after)


def _without(name: str, text: str) -> Change:
    start, end = _span(name, text)
    head = text[:start]
    if head.endswith("\n\n"):
        head = head[:-1]  # the blank line the section was added after
    after = head + text[end:]
    if not after.strip():
        return Change(name, "delete", "it held only pernocta's section", text, None)
    return Change(name, "update", "removes its pernocta section", text, after)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


# ---- verifying


@dataclass(frozen=True)
class Verification:
    ok: bool
    message: str


def verify(directory: Path) -> Verification:
    """Start the registered server as a host would, in `directory`, and list its tools."""
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters

    try:
        server = entry(directory)
    except UsageError as error:
        return Verification(False, error.message)
    if server is None:
        return Verification(False, f"{MCP_JSON} registers no pernocta server")
    command = server.get("command")
    args = server.get("args", [])
    if not isinstance(command, str) or not isinstance(args, list):
        return Verification(False, f"the pernocta server in {MCP_JSON} has no usable command")
    arguments = [str(a) for a in cast(list[object], args)]
    extra = server.get("env", {})
    env = {**os.environ, **(cast(dict[str, str], extra) if isinstance(extra, dict) else {})}
    shown = " ".join([command, *arguments])
    parameters = StdioServerParameters(command=command, args=arguments, cwd=str(directory), env=env)
    found: list[int] = []

    async def start() -> None:
        with anyio.fail_after(VERIFY_SECONDS):
            async with Client(parameters, mode="legacy") as client:
                found.append(len((await client.list_tools()).tools))

    try:
        anyio.run(start)
    except TimeoutError:
        return Verification(False, f"`{shown}` didn't answer within {VERIFY_SECONDS} seconds")
    except Exception as error:  # anything the host would meet starting it
        return Verification(False, f"`{shown}` couldn't be started: {_reason(error)}")
    return Verification(True, f"`{shown}` started and serves {found[0]} tools")


def _reason(error: BaseException) -> str:
    """The innermost error in an exception group, which is what went wrong."""
    inner = cast(tuple[BaseException, ...], getattr(error, "exceptions", ()))
    if inner:
        return _reason(inner[0])
    return str(error) or type(error).__name__


__all__ = ["Change", "Plan", "Verification", "apply", "entry", "plan", "verify"]
