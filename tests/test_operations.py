"""Registration and dispatch (ADR 0034 §3, api.md §9): operations declared as data, and the
command line and the MCP server presenting them. `sample_operations` is a package of one
operation slice, `echo`, as the real ones in `pernocta.operations` are."""

from __future__ import annotations

import json
from pathlib import Path

import click
import pytest
from click.testing import CliRunner, Result

from pernocta import api
from pernocta.api import operations
from pernocta.api.errors import UsageError
from pernocta.cli import _Options, present  # pyright: ignore[reportPrivateUsage]
from pernocta.mcpserver import tools

SAMPLE = "sample_operations"


def test_registered_operations() -> None:
    assert [o.name for o in operations.registered(SAMPLE)] == ["echo"]
    # pernocta's own: each module of `pernocta.operations` declares what it offers.
    assert "format" in [o.name for o in operations.registered()]


def test_one_name_once() -> None:
    with pytest.raises(ValueError, match="registers the operation same"):
        operations.registered("sample_operations_clash")


def test_arguments_are_checked() -> None:
    (echo,) = operations.registered(SAMPLE)
    assert echo.checked({"words": ["hi"]}) == {"words": ["hi"], "times": 1, "loud": False}
    with pytest.raises(UsageError, match="echo takes words, times, loud, not shout"):
        echo.checked({"shout": True})
    with pytest.raises(UsageError, match="`times` is 1 or more"):
        echo.checked({"times": 0})


def test_schemas_include_what_operations_add() -> None:
    assert "EchoResult" in operations.definitions(SAMPLE)
    assert "FormatResult" in operations.definitions()


def _cli(project: Path, *args: str) -> Result:
    group = click.Group("pernocta")
    present(group, operations.registered(SAMPLE))
    return CliRunner().invoke(group, list(args), obj=_Options(project, None), env={"NO_COLOR": "1"})


def test_the_command_line_presents_them(example_copy: Path) -> None:
    said = _cli(example_copy, "sample", "echo", "hi", "there", "--times", "2", "--loud")
    assert (said.exit_code, said.output) == (0, "HI THERE HI THERE\n")
    silent = _cli(example_copy, "sample", "echo", "--format", "json")
    assert silent.exit_code == 1  # the operation's own exit code
    assert json.loads(silent.output) == {"api": api.API_VERSION, "said": "", "by": "person"}
    helped = _cli(example_copy, "sample", "echo", "--help").output
    assert "Say WORDS again." in helped and "--times INTEGER RANGE" in helped
    assert _cli(example_copy, "sample", "echo", "--times", "0").exit_code == 2


def test_the_mcp_server_presents_them(example_copy: Path) -> None:
    (echo,) = [t for t in tools.tools(SAMPLE) if t.name == "echo"]
    assert echo.input_schema()["properties"]["times"]["default"] == 1
    assert echo.output_schema()["title"] == "EchoResult"
    session = api.open_project(example_copy)
    result = echo.call(session, {"words": ["hi"]}, client="claude-code")
    assert result.to_json()["by"] == "agent"
