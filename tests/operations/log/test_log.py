"""`pernocta log` (ADR 0034 §2): the commits that changed a record or its element's code."""

from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema
import pytest

from pernocta import api
from pernocta.api.operations import definitions
from pernocta.requirements import new_file_text
from tests.support import commit_all
from tests.support.cli import run
from tests.support.python import PACKS, STORE, element, python_project
from tests.support.records import change


@pytest.fixture
def history(tmp_path: Path) -> tuple[api.Session, list[str]]:
    """Commits: `store` added; described; its code changed; `util`'s code changed; `store`
    described again in a file without a format version, as before ADR 0035; and that file
    put back in the current format."""
    root = tmp_path / "repo"
    session = python_project(root)
    element(session, "store", "python:app.store:Store")
    element(session, "util", "path:src/app/util.py")
    commits = [commit_all(root, "add store")]
    change(session, "store", description="Keeps items.")
    commits.append(commit_all(root, "describe store"))
    code = root / "src" / "app"
    (code / "store.py").write_text(STORE.replace("return item", "return [item]"), "utf-8")
    commits.append(commit_all(root, "change store's code"))
    (code / "util.py").write_text("def first():\n    return 1\n", "utf-8")
    commits.append(commit_all(root, "change util's code"))
    elements = session.dir / "model" / "elements.toml"
    current = elements.read_text("utf-8")
    old = current.replace('format = "0.17.0"\n\n', "").replace("Keeps items.", "Keeps things.")
    elements.write_text(old, "utf-8")
    commits.append(commit_all(root, "an older format"))
    elements.write_text(current.replace("Keeps items.", "Keeps things."), "utf-8")
    commits.append(commit_all(root, "back to the current format"))
    return session, commits


def _log(session: api.Session, *args: str) -> tuple[int, str]:
    result = run(session.dir.parent, "log", *args, packs=PACKS)
    return result.exit_code, result.stdout if result.exit_code == 0 else result.output


def _commits(output: str) -> list[str]:
    """The subjects of the commits listed, in order."""
    return re.findall(r"^[0-9a-f]{12} \d{4}-\d\d-\d\d tester: (.*)$", output, flags=re.MULTILINE)


def test_an_elements_log(history: tuple[api.Session, list[str]]) -> None:
    session, _ = history
    code, out = _log(session, "store")
    assert code == 0
    lines = out.splitlines()
    assert lines[0].startswith("log of element store (E-")
    assert _commits(out) == [
        "an older format",
        "change store's code",
        "describe store",
        "add store",
    ]
    index = lines.index(next(line for line in lines if line.endswith(": an older format")))
    assert lines[index + 1] == "  changed: description"
    assert "  code src/app/store.py" in lines
    assert "  changed: description" in lines and "  added" in lines


def test_the_log_of_records(history: tuple[api.Session, list[str]]) -> None:
    session, _ = history
    _, out = _log(session)
    assert _commits(out) == ["an older format", "describe store", "add store"]
    assert "  changed  element store (E-" in out
    _, limited = _log(session, "--limit", "1")
    assert _commits(limited) == ["an older format"]
    assert limited.splitlines()[-1] == "older commits left out: --limit for more"


def test_json(history: tuple[api.Session, list[str]]) -> None:
    session, commits = history
    data = json.loads(_log(session, "store", "--format", "json")[1])
    jsonschema.validate(data, {"$defs": dict(definitions()), "$ref": "#/$defs/LogResult"})
    assert data["ref"]["path"] == "store" and data["more"] is False
    [record] = data["entries"][0]["records"]
    assert data["entries"][0]["commit"] == commits[4]
    assert (record["change"], record["fields"], record["path"]) == (
        "changed",
        ["description"],
        "store",
    )


def test_a_requirements_log(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    session = python_project(root)
    requirements = session.dir / "requirements"
    requirements.mkdir()
    path = requirements / "R-0000000A-fetch.md"
    path.write_text(new_file_text("R-0000000A", "Fetch", "functional", None), "utf-8")
    commit_all(root, "add a requirement")
    path.write_text(path.read_text("utf-8").replace("title: Fetch", "title: Fetch it"), "utf-8")
    commit_all(root, "retitle it")
    path.write_text(path.read_text("utf-8").replace("---\n\n", "---\n\nBody.\n\n", 1), "utf-8")
    commit_all(root, "write it")
    _, out = _log(session, "R-0000000A")
    assert _commits(out) == ["write it", "retitle it", "add a requirement"]
    assert out.splitlines()[3::2] == ["  changed: text", "  changed: title", "  added"]


def test_outside_a_repository(tmp_path: Path) -> None:
    session = python_project(tmp_path / "repo")
    code, out = _log(session)
    assert code == 2 and "there is no history to read" in out
