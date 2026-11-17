"""`pernocta format` (cli.md): `--check`, and rewriting."""

from __future__ import annotations

from pathlib import Path

from tests.support.cli import run


def test_format(repo: Path) -> None:
    assert run(repo, "format", "--check").exit_code == 0
    ports = repo / "pernocta" / "model" / "ports.toml"
    ports.write_text(ports.read_text("utf-8").replace('name = "results"', 'name  = "results"'))
    checked = run(repo, "format", "--check")
    assert (checked.exit_code, checked.stdout) == (1, "not canonical: model/ports.toml\n")
    rewritten = run(repo, "format")
    assert (rewritten.exit_code, rewritten.stdout) == (0, "rewrote: model/ports.toml\n")
    assert run(repo, "format", "--check").exit_code == 0
