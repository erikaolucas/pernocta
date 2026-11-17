"""Globs against the project's files (record-format §2.5): what git ignores is left out."""

from __future__ import annotations

import subprocess
from pathlib import Path

from conftest import REPO, copy_example, locked

from pernocta import api
from pernocta.code.index import matching_files

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _files(root: Path, *paths: str) -> None:
    for path in paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("x = 1\n")


def test_what_git_ignores_is_left_out(tmp_path: Path) -> None:
    _files(
        tmp_path,
        "src/a.py",
        "src/__pycache__/a.cpython-313.pyc",
        "src/b.pyc",
        "src/kept.pyc",
        "build/out.py",
        "src/new.py",
    )
    (tmp_path / ".gitignore").write_text("__pycache__/\n*.pyc\nbuild/\n")
    # Outside a work tree, only `.git` would be left out.
    assert matching_files(tmp_path, "src/**") == [
        "src/__pycache__/a.cpython-313.pyc",
        "src/a.py",
        "src/b.pyc",
        "src/kept.pyc",
        "src/new.py",
    ]
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "src/a.py")
    _git(tmp_path, "add", "-f", "src/kept.pyc")  # tracked, so not ignored
    assert matching_files(tmp_path, "**") == [
        ".gitignore",
        "src/a.py",
        "src/kept.pyc",
        "src/new.py",
    ]
    assert matching_files(tmp_path, "build/*.py") == []
    # A project in a directory git ignores is judged as if git weren't there.
    _files(tmp_path, "build/project/src/c.py")
    assert matching_files(tmp_path / "build" / "project", "**") == ["src/c.py"]


def test_a_changed_gitignore_is_a_new_load(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    copy_example(root)
    _git(root, "init", "-q")
    session = api.open_project(root, PACKS)
    locked(session)
    before = session.load()  # pyright: ignore[reportPrivateUsage]
    assert before.code is not None
    assert "src/quakelog/store.py" in {f for files in before.code.files.values() for f in files}
    (root / ".gitignore").write_text("src/quakelog/store.py\n")
    after = session.load()  # pyright: ignore[reportPrivateUsage]
    assert after is not before
    code = after.code
    assert code is not None
    assert "src/quakelog/store.py" not in {f for files in code.files.values() for f in files}
