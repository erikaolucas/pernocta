"""The LikeC4 exporter (ADR 0027 §1): canonical text, compared byte for byte, and valid in
LikeC4 itself where it is installed.

To validate, put LikeC4 1.60.0 on the PATH (`npm install -g likec4@1.60.0`) or name its
command in `PERNOCTA_LIKEC4`. To rewrite the expected file after a deliberate change, run
the tests with `PERNOCTA_UPDATE_EXPORTS=1`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from conftest import REPO, copy_example

from pernocta import api
from pernocta.cli import main
from pernocta.cli import serve as serving
from pernocta.export import likec4

PACKS = REPO / "tests" / "packs" / "quakelog"
EXPECTED = REPO / "tests" / "exports" / "likec4" / "example.c4"
PERSON = api.Actor("person", "tester")


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    copy_example(root)
    session = api.open_project(root, PACKS)
    session.lock(PERSON)
    return session


@pytest.fixture
def tricky(tmp_path: Path) -> api.Session:
    """Names LikeC4 reserves, connections it refuses, attributes, a root view."""
    root = tmp_path / "tricky"
    api.init(root, name="tricky")
    session = api.open_project(root, PACKS)
    create = session.create
    create(
        "kind",
        {
            "name": "custom.box",
            "applies_to": ["element"],
            "attrs": {
                "external": {"type": "any"},
                "size": {"type": "any"},
                "technology": {"type": "any"},
            },
        },
    )
    box = {"exact": ["custom.box"]}
    create("element", {"name": "views", "kinds": box, "lifecycle_status": "proposed"})
    create("element", {"name": "this", "parent": "views", "kinds": box})
    create(
        "element",
        {
            "name": "ok",
            "kinds": box,
            "description": 'Says "hello"\nand a back\\slash.',
            "attrs": {"external": True, "size": 3, "technology": "Rust"},
        },
    )
    ports = {
        (owner, name): create("port", {"element": owner, "name": name, "direction": d})
        .created[0]
        .id
        for owner, name, d in (
            ("views", "down", "produces"),
            ("views.this", "up", "consumes"),
            ("ok", "out", "produces"),
            ("ok", "back", "consumes"),
            ("ok", "spare", "consumes"),
            ("views.this", "call", "produces"),
        )
    }
    for source, target in (
        (("views", "down"), ("views.this", "up")),  # into a child
        (("ok", "out"), ("ok", "back")),  # within one element
        (("views.this", "call"), ("ok", "back")),
    ):
        create(
            "connection",
            {"from": ports[source], "to": ports[target], "kinds": {"exact": ["trigger"]}},
        )
    create("view", {"name": "root", "depth": 1})
    create("view", {"name": "of", "of": "views", "depth": 1})
    return session


def test_the_example(example: api.Session) -> None:
    result = example.export("likec4")
    assert result.out == (example.dir / ".cache" / "likec4").resolve()
    assert sorted(result.files) == ["likec4.config.json", "pernocta.c4"]
    assert json.loads(result.files["likec4.config.json"])["name"] == "quakelog"
    text = result.files["pernocta.c4"]
    if os.environ.get("PERNOCTA_UPDATE_EXPORTS"):
        EXPECTED.parent.mkdir(parents=True, exist_ok=True)
        EXPECTED.write_text(text, encoding="utf-8", newline="\n")
    assert text == EXPECTED.read_text(encoding="utf-8")
    assert example.export("likec4").files == result.files  # canonical


def test_names_and_connections_likec4_refuses(tricky: api.Session) -> None:
    text = tricky.export("likec4").files["pernocta.c4"]
    assert 'views_ = custom_box "views" {' in text
    assert 'this_ = custom_box "this"' in text
    assert "views_.this_ -[trigger]-> ok {" in text
    # Into a child, and within one element: listed, not drawn.
    assert "-[trigger]-> views_.this_" not in text
    assert "ok -[trigger]-> ok" not in text
    assert '"C-' in text and "views.this:up" in text and "ok:out → ok:back" in text
    assert 'ports ["spare consumes"]' in text
    # Attributes: `true` is a tag, `technology` LikeC4's own, the rest metadata.
    assert "#external" in text and 'technology "Rust"' in text and 'size_ "3"' in text
    assert 'description "Says \\"hello\\"\nand a back\\\\slash."' in text
    # Lifecycle tags have styles; the root view is LikeC4's `index`.
    assert "style element.tag = #proposed {\n    border dashed" in text
    assert "view index {" in text and "view of_ of views_ {" in text


def test_one_view(tricky: api.Session) -> None:
    text = tricky.export("likec4", view="of").files["pernocta.c4"]
    assert "view of_ of views_" in text and "view index" not in text
    with pytest.raises(api.UnknownReference):
        tricky.export("likec4", view="nothing")
    with pytest.raises(api.UsageError):
        tricky.export("svg")


def test_requirement_links_are_relative_to_the_output(example: api.Session) -> None:
    out = example.dir.parent / "docs" / "diagrams"
    text = example.export("likec4", out=out).files["pernocta.c4"]
    assert "link ../../pernocta/requirements/R-EY9YGQ5V-fetch-window.md " in text


def test_the_cli_writes_what_changed(example: api.Session) -> None:
    def run() -> list[str]:
        result = CliRunner().invoke(
            main, ["-C", str(example.dir.parent), "--packs-dir", str(PACKS), "export", "likec4"]
        )
        assert result.exit_code == 0, result.output
        return result.stdout.splitlines()

    assert run() == [
        "wrote pernocta/.cache/likec4/likec4.config.json",
        "wrote pernocta/.cache/likec4/pernocta.c4",
    ]
    assert run() == []


def _likec4() -> str | None:
    return os.environ.get("PERNOCTA_LIKEC4") or shutil.which("likec4")


@pytest.mark.skipif(_likec4() is None, reason="LikeC4 isn't installed")
@pytest.mark.parametrize("project", ["example", "tricky"])
def test_likec4_accepts_it(project: str, request: pytest.FixtureRequest, tmp_path: Path) -> None:
    session: api.Session = request.getfixturevalue(project)
    command = _likec4()
    assert command is not None
    version = subprocess.run([command, "--version"], capture_output=True, text=True, check=True)
    assert version.stdout.strip() == likec4.VERSION
    out = tmp_path / "out"
    out.mkdir()
    for name, content in session.export("likec4", out=out).files.items():
        (out / name).write_text(content, encoding="utf-8")
    checked = subprocess.run(
        [command, "validate", "--json", str(out)], capture_output=True, text=True, timeout=120
    )
    report = json.loads(checked.stdout)
    assert report["valid"], report["errors"]


# ---- `--serve` (cli.md §5.11)

FAKE = """\
import json, pathlib, sys, time
here = pathlib.Path(__file__).parent
(here / "args.json").write_text(json.dumps(sys.argv[1:]))
while not (here / "stop").exists():
    time.sleep(0.05)
sys.exit(3)
"""


def test_how_likec4_is_found(monkeypatch: pytest.MonkeyPatch) -> None:
    found: dict[str, str] = {"likec4": "/bin/likec4", "npx": "/bin/npx"}
    monkeypatch.setattr(serving.shutil, "which", found.get)
    monkeypatch.setenv("PERNOCTA_LIKEC4", "npx likec4@1.60.0")
    assert serving.likec4_command() == ["npx", "likec4@1.60.0"]
    monkeypatch.delenv("PERNOCTA_LIKEC4")
    assert serving.likec4_command() == ["/bin/likec4"]
    del found["likec4"]
    assert serving.likec4_command() == ["/bin/npx", "--yes", f"likec4@{likec4.VERSION}"]
    del found["npx"]
    with pytest.raises(serving.NoLikeC4, match=r"needs Node\.js"):
        serving.likec4_command()


def test_serve_exports_again_on_changes(example: api.Session, tmp_path: Path) -> None:
    fake = tmp_path / "fake" / "likec4.py"
    fake.parent.mkdir()
    fake.write_text(FAKE, encoding="utf-8")
    root = example.dir.parent
    outcome: dict[str, Result] = {}

    def run() -> None:
        outcome["result"] = CliRunner().invoke(
            main,
            ["-C", str(root), "--packs-dir", str(PACKS), "export", "likec4", "--serve"],
            env={"PERNOCTA_LIKEC4": f"{sys.executable} {fake}"},
        )

    thread = threading.Thread(target=run)
    thread.start()
    try:
        args = fake.parent / "args.json"
        _until(args.exists)
        out = example.dir / ".cache" / "likec4"
        assert json.loads(args.read_text("utf-8")) == ["start", str(out.resolve())]
        api.open_project(root, PACKS).create("element", {"name": "parser", "parent": "quakelog"})
        exported = out / "pernocta.c4"
        _until(lambda: 'parser = unit "parser"' in exported.read_text("utf-8"))
    finally:
        (fake.parent / "stop").touch()
        thread.join(timeout=30)
    result = outcome["result"]
    assert result.exit_code == 3  # the server's own, when it exits by itself
    assert result.stdout.count("wrote pernocta/.cache/likec4/pernocta.c4") == 2


def test_serve_without_likec4(example: api.Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serving.shutil, "which", _nowhere)
    monkeypatch.delenv("PERNOCTA_LIKEC4", raising=False)
    result = CliRunner().invoke(
        main,
        ["-C", str(example.dir.parent), "--packs-dir", str(PACKS), "export", "likec4", "--serve"],
    )
    assert result.exit_code == 2
    assert "LikeC4 needs Node.js" in result.stderr


def _nowhere(name: str) -> None:
    del name


def _until(condition: Callable[[], bool], seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)
