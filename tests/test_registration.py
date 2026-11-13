"""Registering the MCP server (ADR 0028 §3, cli.md §5.1): `pernocta init --mcp` detects,
proposes, applies, verifies and removes, and touches nothing but its two files."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from pernocta import api
from pernocta.cli import main
from pernocta.mcpserver import registration
from pernocta.mcpserver.registration import BEGIN, END, SECTION, SERVER

NOTES = "# My project\n\nSome notes.\n"


@pytest.fixture(autouse=True)
def on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """`pernocta` on PATH, as installed: the one this test runs."""
    bin_dir = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", bin_dir + os.pathsep + os.environ.get("PATH", ""))


def _applied(directory: Path, remove: bool = False) -> list[str]:
    return registration.apply(registration.plan(directory, remove=remove))


def test_a_bare_directory(tmp_path: Path) -> None:
    shown = registration.plan(tmp_path)
    assert [(c.path, c.action) for c in shown.changes] == [
        (".mcp.json", "create"),
        ("CLAUDE.md", "create"),
    ]
    assert shown.notes == ()
    assert list(tmp_path.iterdir()) == []  # a plan writes nothing
    assert registration.apply(shown) == [".mcp.json", "CLAUDE.md"]
    assert json.loads((tmp_path / ".mcp.json").read_text()) == {"mcpServers": {"pernocta": SERVER}}
    assert (tmp_path / "CLAUDE.md").read_text() == SECTION
    again = registration.plan(tmp_path)
    assert [c.action for c in again.changes] == ["unchanged", "unchanged"]
    # Removing gives the directory back as it was.
    assert _applied(tmp_path, remove=True) == [".mcp.json", "CLAUDE.md"]
    assert list(tmp_path.iterdir()) == []


def test_existing_files_are_kept(tmp_path: Path) -> None:
    other = {"command": "x", "args": ["--serve"]}
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": other}}))
    (tmp_path / "CLAUDE.md").write_text(NOTES)
    _applied(tmp_path)
    servers = json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"]
    assert servers == {"other": other, "pernocta": SERVER}
    assert (tmp_path / "CLAUDE.md").read_text() == NOTES + "\n" + SECTION
    _applied(tmp_path, remove=True)
    assert json.loads((tmp_path / ".mcp.json").read_text()) == {"mcpServers": {"other": other}}
    assert (tmp_path / "CLAUDE.md").read_text() == NOTES


def test_a_file_without_a_final_newline_comes_back_with_one(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_text("notes")
    _applied(tmp_path)
    assert (tmp_path / "CLAUDE.md").read_text() == "notes\n\n" + SECTION
    _applied(tmp_path, remove=True)
    assert (tmp_path / "CLAUDE.md").read_text() == "notes\n"


def test_a_changed_entry_is_left_alone(tmp_path: Path) -> None:
    mine = {"command": "uv", "args": ["run", "pernocta", "mcp"]}
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"pernocta": mine}}))
    (mcp_json,) = [c for c in registration.plan(tmp_path).changes if c.path == ".mcp.json"]
    assert (mcp_json.action, mcp_json.reason) == ("unchanged", "pernocta is registered already")
    assert registration.entry(tmp_path) == mine


def test_which_instructions_file(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text(NOTES)
    assert [c.path for c in registration.plan(tmp_path).changes][1:] == ["AGENTS.md"]
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n")
    assert [c.path for c in registration.plan(tmp_path).changes][1:] == ["CLAUDE.md"]
    # Wherever the section is already, it is kept there and brought up to date.
    old = f"{NOTES}\n{BEGIN}\nAn older section.\n{END}\n\n## Later\n"
    (tmp_path / "AGENTS.md").write_text(old)
    (change,) = registration.plan(tmp_path).changes[1:]
    assert (change.path, change.action) == ("AGENTS.md", "update")
    assert change.after == f"{NOTES}\n{SECTION}\n## Later\n"


def test_refusals(tmp_path: Path) -> None:
    (tmp_path / ".mcp.json").write_text("{not json")
    with pytest.raises(api.UsageError, match=r"\.mcp\.json isn't valid JSON"):
        registration.plan(tmp_path)
    (tmp_path / ".mcp.json").write_text('{"mcpServers": []}')
    with pytest.raises(api.UsageError, match=r"`mcpServers` in \.mcp\.json isn't an object"):
        registration.plan(tmp_path)
    (tmp_path / ".mcp.json").unlink()
    (tmp_path / "CLAUDE.md").write_text(f"{BEGIN}\nno end\n")
    with pytest.raises(api.UsageError, match="not its end"):
        registration.plan(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(NOTES)
    shown = registration.plan(tmp_path)
    (tmp_path / "CLAUDE.md").write_text(NOTES + "More.\n")
    with pytest.raises(api.UsageError, match=r"CLAUDE\.md changed after it was shown"):
        registration.apply(shown)
    assert not (tmp_path / ".mcp.json").exists()  # nothing at all was written


def test_a_command_not_on_path_is_noted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    (note,) = registration.plan(tmp_path).notes
    assert note.startswith("`pernocta` isn't on PATH here.")
    assert registration.plan(tmp_path, remove=True).notes == ()


def test_verify(tmp_path: Path) -> None:
    assert registration.verify(tmp_path) == registration.Verification(
        False, ".mcp.json registers no pernocta server"
    )
    api.init(tmp_path, "demo")
    _applied(tmp_path)
    verified = registration.verify(tmp_path)
    assert verified.ok, verified.message
    assert verified.message == "`pernocta mcp` started and serves 9 tools"
    broken: dict[str, object] = {"command": "no-such-command-pernocta", "args": []}
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"pernocta": broken}}))
    failed = registration.verify(tmp_path)
    assert not failed.ok and failed.message.startswith(
        "`no-such-command-pernocta` couldn't be started:"
    )


# ---- the command


def _init(root: Path, *arguments: str, answer: str | None = None) -> Result:
    return CliRunner().invoke(main, ["init", str(root), *arguments], input=answer)


def test_init_mcp_is_a_dry_run_away_from_a_terminal(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_text(NOTES)
    shown = _init(tmp_path, "--mcp", "--name", "demo")
    assert shown.exit_code == 0, shown.output
    lines = shown.stdout.splitlines()
    assert lines[:2] == [
        "create pernocta/: a new, empty project named demo",
        "create .mcp.json: registers the pernocta server",
    ]
    assert "update CLAUDE.md: adds a section on pernocta at the end" in lines
    assert "  +## pernocta" in lines
    assert lines[-1].startswith("nothing written: not at a terminal")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["CLAUDE.md"]
    dry = _init(tmp_path, "--mcp", "--dry-run")
    assert dry.stdout.splitlines()[-1] == "dry run: nothing written"


def test_init_mcp_writes_verifies_and_removes(tmp_path: Path) -> None:
    written = _init(tmp_path, "--mcp", "--yes", "--name", "demo")
    assert written.exit_code == 0, written.output
    lines = written.stdout.splitlines()
    assert "created pernocta/pernocta.toml" in lines
    assert "wrote .mcp.json" in lines and "wrote CLAUDE.md" in lines
    assert "verified: `pernocta mcp` started and serves 9 tools" in lines
    assert 'name = "demo"' in (tmp_path / "pernocta" / "pernocta.toml").read_text()
    again = _init(tmp_path, "--mcp", "--dry-run")
    assert "nothing to write" in again.stdout.splitlines()
    removed = _init(tmp_path, "--mcp", "--remove", "--yes")
    assert removed.exit_code == 0, removed.output
    assert "deleted .mcp.json" in removed.stdout.splitlines()
    # The project is the person's data, not part of the registration: it stays.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["pernocta"]


def test_init_mcp_asks_at_a_terminal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pernocta.cli as cli

    monkeypatch.setattr(cli, "_interactive", lambda: True)
    declined = _init(tmp_path, "--mcp", answer="n\n")
    assert "nothing written" in declined.stdout and not (tmp_path / "pernocta").exists()
    accepted = _init(tmp_path, "--mcp", answer="y\n")
    assert accepted.exit_code == 0, accepted.output
    assert (tmp_path / ".mcp.json").is_file()


def test_init_mcp_fails_when_it_cant_verify(tmp_path: Path) -> None:
    api.init(tmp_path, "demo")
    broken = {"command": "no-such-command-pernocta", "args": ["mcp"]}
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"pernocta": broken}}))
    result = _init(tmp_path, "--mcp", "--yes")
    assert result.exit_code == 1
    assert result.stdout.splitlines()[-1].startswith("not verified: `no-such-command-pernocta")


def test_init_flags(tmp_path: Path) -> None:
    alone = _init(tmp_path, "--yes")
    assert alone.exit_code == 2 and "go with --mcp" in alone.stderr
    both = _init(tmp_path, "--mcp", "--yes", "--dry-run")
    assert both.exit_code == 2 and "can't go together" in both.stderr
    assert list(tmp_path.iterdir()) == []
