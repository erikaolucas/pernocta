"""pernocta as a whole: what its operation slices offer together through both interfaces,
and its tests laid out by slice (ADR 0034 §4, §8)."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from pernocta.api import operations
from pernocta.main import main
from pernocta.mcpserver.prompts import PROMPTS
from pernocta.mcpserver.resources import RESOURCES
from pernocta.mcpserver.tools import TOOLS
from tests.conftest import slices

SRC = Path(operations.__file__).parents[1]


def test_the_tools_and_prompts() -> None:
    assert sorted(t.name for t in TOOLS) == [
        "check",
        "context_for_change",
        "create",
        "diff",
        "get",
        "list",
        "new_requirement",
        "remove",
        "update",
        "use_template",
    ]
    assert [p.name for p in PROMPTS] == ["review_drift", "scope_change"]


def test_the_resources() -> None:
    assert [r.uri for r in RESOURCES] == [
        "pernocta://connection/{id}",
        "pernocta://domain/{name}",
        "pernocta://element/{id}",
        "pernocta://findings",
        "pernocta://icon/{kind}",
        "pernocta://instance/{id}",
        "pernocta://invariant/{id}",
        "pernocta://kind/{name}",
        "pernocta://port/{id}",
        "pernocta://requirement/{id}",
        "pernocta://template/{owner}/{id}",
        "pernocta://type/{name}",
        "pernocta://view/{id}",
    ]


def test_the_commands() -> None:
    helped = CliRunner().invoke(main, ["--help"]).stdout
    commands = [line.split()[0] for line in helped.split("Commands:\n")[1].splitlines()]
    assert commands == [
        "check",
        "context",
        "diff",
        "element",
        "export",
        "format",
        "init",
        "invariant",
        "link",
        "log",
        "mcp",
        "pack",
        "port",
        "req",
        "show",
        "status",
        "template",
        "unlink",
        "view",
    ]


def test_every_slice_has_its_tests() -> None:
    """Each operation slice, and each interface, has a directory of tests that `-S` names."""
    found = {d.name for d in (SRC / "operations").iterdir() if (d / "__init__.py").is_file()}
    named = slices()
    assert found | {"cli", "mcp"} <= named.keys()
    assert all(any(named[n].glob("test_*.py")) for n in found | {"cli", "mcp"})
