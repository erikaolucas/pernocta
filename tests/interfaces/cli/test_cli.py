"""The `pernocta` command line (docs/spec/cli.md, ADR 0034 §3): commands built from the
operations registered, their errors and exit codes, through Click's test runner. The
operations are the sample ones (`tests.support.sample_operations`), so these tests need
none of pernocta's operation slices."""

from __future__ import annotations

import json
from pathlib import Path

import click
from click.testing import CliRunner, Result

from pernocta import api
from pernocta.api import operations
from pernocta.cli import _Options, present  # pyright: ignore[reportPrivateUsage]
from pernocta.main import main
from tests.support import PACKS, SAMPLE


def _cli(project: Path, *args: str) -> Result:
    group = click.Group("pernocta")
    present(group, operations.registered(SAMPLE))
    return CliRunner().invoke(
        group, list(args), obj=_Options(project, PACKS), env={"NO_COLOR": "1"}
    )


def test_the_command_line_presents_them(example_copy: Path) -> None:
    said = _cli(example_copy, "sample", "echo", "hi", "there", "--times", "2", "--loud")
    assert (said.exit_code, said.output) == (0, "HI THERE HI THERE\n")
    silent = _cli(example_copy, "sample", "echo", "--format", "json")
    assert silent.exit_code == 1  # the operation's own exit code
    assert json.loads(silent.output) == {"api": api.API_VERSION, "said": "", "by": "person"}
    helped = _cli(example_copy, "sample", "echo", "--help").output
    assert "Say WORDS again." in helped and "--times INTEGER RANGE" in helped
    assert _cli(example_copy, "sample", "echo", "--times", "0").exit_code == 2
    counted = _cli(example_copy, "sample", "count", "element")
    assert (counted.exit_code, counted.output) == (0, "10 elements\n")


def test_a_project_that_cant_load(example_copy: Path) -> None:
    (example_copy / "model" / "elements.toml").write_text("not toml [", encoding="utf-8")
    text = _cli(example_copy, "sample", "count", "element")
    assert text.exit_code == 2
    assert text.stderr.startswith("pernocta: the project can't be loaded: 1 problem\n")
    assert text.stderr.splitlines()[1].startswith("  model/elements.toml")
    as_json = _cli(example_copy, "sample", "count", "element", "--format", "json")
    assert as_json.exit_code == 2
    assert json.loads(as_json.stdout)["error"]["type"] == "ProjectLoadError"


def test_no_project(tmp_path: Path) -> None:
    result = _cli(tmp_path, "sample", "count", "element")
    assert result.exit_code == 2
    assert "no pernocta project in" in result.stderr


def test_help_and_version() -> None:
    # The entry point's command line: every registered command, and `mcp`.
    runner = CliRunner()
    helped = runner.invoke(main, ["--help"]).stdout
    for operation in operations.registered():
        if operation.terminal is not None:
            assert f"  {operation.terminal.command[0]} " in helped
    assert "version" in runner.invoke(main, ["--version"]).stdout
