"""The command line, through Click's test runner, as the tests of every slice drive it."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner, Result

from pernocta.cli import main
from tests.support import PACKS


def run(where: Path, *args: str, packs: Path = PACKS) -> Result:
    """`pernocta -C <where> --packs-dir <packs> <args>`, without colour."""
    return CliRunner().invoke(
        main, ["-C", str(where), "--packs-dir", str(packs), *args], env={"NO_COLOR": "1"}
    )


def ok(where: Path, *args: str) -> Result:
    """`run`, which must succeed."""
    result = run(where, *args)
    assert result.exit_code == 0, result.output
    return result
