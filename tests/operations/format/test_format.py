"""`format` (api.md §4.5, ADR 0010): every file in canonical form, generated blocks of
requirement files included, and never over changes it didn't see."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import api
from pernocta.operations.format import work as format_work
from pernocta.operations.format.work import format as format_project
from pernocta.requirements import (
    render_block,
)
from tests.support import PERSON


def test_format(example: api.Session) -> None:
    ports = example.dir / "model" / "ports.toml"
    canonical = ports.read_text(encoding="utf-8")
    ports.write_text(canonical.replace('name = "results"', 'name   =   "results"'), "utf-8")
    checked = format_project(example, check_only=True)
    assert checked.to_json() == {
        "api": "0.1.0",
        "rewritten": ["model/ports.toml"],
        "canonical": False,
    }
    assert ports.read_text(encoding="utf-8") != canonical  # nothing written
    assert format_project(example, actor=api.Actor("person", "tester")).rewritten == (
        "model/ports.toml",
    )
    assert ports.read_text(encoding="utf-8") == canonical
    assert format_project(example).canonical


def test_format_never_overwrites_unseen_changes(
    example: api.Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ports = example.dir / "model" / "ports.toml"
    ports.write_text(ports.read_text("utf-8").replace('name = "results"', 'name  = "results"'))
    snapshots = iter([{Path("model/ports.toml"): "before"}, {Path("model/ports.toml"): "after"}])

    def files(pernocta_dir: Path) -> dict[Path, str]:
        return next(snapshots)

    monkeypatch.setattr(format_work, "_files", files)
    with pytest.raises(api.StaleWrite) as raised:
        format_project(example)
    assert raised.value.files == ("model/ports.toml",)


@pytest.fixture
def fresh(tmp_path: Path) -> api.Session:
    api.init(tmp_path)
    return api.open_project(tmp_path)


def _write(session: api.Session, name: str, text: str) -> Path:
    path = session.dir / "requirements" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _codes(session: api.Session) -> list[str]:
    return [f.code for f in session.load().findings]


def test_stale_blocks_are_reported_and_formatted(example: api.Session) -> None:
    path = example.dir / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("- [E-Z8H0AMQJ]", "- [E-Z8H0AMQX]"), encoding="utf-8")
    (stale,) = [f for f in example.load().findings if f.code == "RL2"]
    assert (stale.location.line, str(stale.severity)) == (19, "warning")
    checked = format_project(example, check_only=True)
    assert not checked.canonical
    assert list(checked.rewritten) == ["requirements/R-EY9YGQ5V-fetch-window.md"]
    format_project(example, actor=PERSON)
    assert path.read_text(encoding="utf-8") == original


def test_format_adds_a_missing_block(fresh: api.Session) -> None:
    text = "---\nformat: 0.17.0\nid: R-AAAAAAAA\ntitle: a\nkind: functional\n---\n\nBody.\n"
    path = _write(fresh, "R-AAAAAAAA-a.md", text)
    assert "RL2" in _codes(fresh)
    format_project(fresh, actor=PERSON)
    assert path.read_text(encoding="utf-8") == f"{text}\n{render_block([])}\n"
    assert "RL2" not in _codes(fresh)
