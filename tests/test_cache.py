"""A long-lived session's cache (phase 3, 3b): what it keeps, and that it never differs
from a fresh load."""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from conftest import EXAMPLE, REPO, copy_example, locked
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pernocta import api
from pernocta.code import grammars
from pernocta.operations.authoring.work import create, update

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


def _example(root: Path) -> api.Session:
    copy_example(root)
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def _everything(session: api.Session) -> dict[str, Any]:
    """All a frontend can ask a session, as JSON."""
    seen: dict[str, Any] = {"check": api.CheckResult(session.load().findings).to_json()}
    for record_type in ("element", "port", "connection", "invariant", "view", "requirement"):
        items = session.list(record_type, limit=1000).items
        seen[record_type] = [session.get(item["id"]).to_json() for item in items]
    return seen


def _same_as_fresh(session: api.Session) -> None:
    fresh = api.open_project(session.dir, PACKS)
    assert _everything(session) == _everything(fresh)


def test_an_unchanged_project_is_loaded_once(tmp_path: Path) -> None:
    session = _example(tmp_path / "repo")
    first = session.load()  # pyright: ignore[reportPrivateUsage]
    assert session.load() is first  # pyright: ignore[reportPrivateUsage]
    session.load()
    session.get("quakelog.sync")
    assert session.load() is first  # pyright: ignore[reportPrivateUsage]


def test_what_invalidates(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    session = _example(root)
    pernocta = root / "pernocta"
    edits: list[tuple[str, Callable[[], object]]] = [
        ("a model file by hand", lambda: _append(pernocta / "model" / "elements.toml", "\n")),
        ("a write", lambda: update(session, "quakelog.sync", set={"name": "syncer"})),
        (
            "a requirement",
            lambda: _append(
                pernocta / "requirements" / "R-SXTTFEN4-idempotent-upsert.md", "\n# More\n"
            ),
        ),
        (
            "a new code file",
            lambda: (root / "src" / "quakelog" / "extra.py").write_text("def f():\n    pass\n"),
        ),
        ("a code file", lambda: (root / "src" / "quakelog" / "store.py").write_text("X = 1\n")),
        ("a deleted code file", lambda: (root / "src" / "quakelog" / "cli.py").unlink()),
        (
            "the configuration",
            lambda: _replace(pernocta / "pernocta.toml", "src/**/*.py", "src/quakelog/s*.py"),
        ),
    ]
    for what, edit in edits:
        before = session.load()  # pyright: ignore[reportPrivateUsage]
        edit()
        assert session.load() is not before, what  # pyright: ignore[reportPrivateUsage]
        _same_as_fresh(session)


def test_the_grammars_available(tmp_path: Path) -> None:
    session = _example(tmp_path / "repo")
    assert "D9" not in {f.code for f in session.load().findings}
    previous = grammars.use(grammars.Preloaded({}))
    try:
        assert "D9" in {f.code for f in session.load().findings}
    finally:
        grammars.use(previous)
    assert "D9" not in {f.code for f in session.load().findings}


def test_a_change_within_one_clock_tick(tmp_path: Path) -> None:
    """Same size, same modification time, different content: caught while it is recent.
    (A file read long after it was last changed is compared by size and time only, as git
    does: restoring an old time on a same-size edit isn't seen.)"""
    session = _example(tmp_path / "repo")
    path = tmp_path / "repo" / "src" / "quakelog" / "store.py"
    path.write_text(path.read_text("utf-8"), "utf-8")  # recent, as an edit would be
    session.load()
    stat = path.stat()
    text = path.read_text("utf-8")
    path.write_text(text.replace("EventStore", "EventStorX"), "utf-8")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert "D1" in {f.code for f in session.load().findings}


def test_a_project_that_stops_loading_and_recovers(tmp_path: Path) -> None:
    session = _example(tmp_path / "repo")
    elements = tmp_path / "repo" / "pernocta" / "model" / "elements.toml"
    good = elements.read_text("utf-8")
    session.load()
    elements.write_text("not toml [", "utf-8")
    try:
        session.load()
    except api.ProjectLoadError:
        pass
    else:
        raise AssertionError("expected ProjectLoadError")
    elements.write_text(good, "utf-8")
    _same_as_fresh(session)


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text("utf-8")
    assert old in text
    path.write_text(text.replace(old, new), "utf-8")


def _append(path: Path, text: str) -> None:
    path.write_text(path.read_text("utf-8") + text, "utf-8")


# ---- the rule: a cached answer equals a fresh load

QUAKELOG = "E-8JRH24SB"  # the example's top-level element


def _edit(root: Path, session: api.Session, operation: str, n: int) -> None:
    pernocta = root / "pernocta"
    code = root / "src" / "quakelog"
    match operation:
        case "write":
            elements = session.list("element").items
            target = elements[n % len(elements)]["id"]
            with contextlib.suppress(api.PernoctaError):  # a name another sibling has
                update(session, target, set={"name": f"renamed_{n}"})
        case "create":
            # By ID: a "write" may have renamed quakelog.
            create(session, "element", {"name": f"new_{n}", "parent": QUAKELOG}, actor=PERSON)
        case "hand":
            _append(pernocta / "model" / "ports.toml", "\n" * (n % 2 + 1))
        case "requirement":
            _append(pernocta / "requirements" / "R-3FC8JVSW-deleted-events.md", f"\n## Part {n}\n")
        case "code":
            (code / f"extra_{n % 3}.py").write_text(f"def f_{n}():\n    pass\n", "utf-8")
        case "remove":
            for path in sorted(code.glob("extra_*.py"))[:1]:
                path.unlink()
        case "touch":
            path = code / "sync.py"
            path.write_text(path.read_text("utf-8"), "utf-8")
        case _:
            raise AssertionError(operation)


OPERATIONS = ("write", "create", "hand", "requirement", "code", "remove", "touch")


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(st.tuples(st.sampled_from(OPERATIONS), st.integers(0, 50)), max_size=5))
def test_cached_equals_fresh(steps: list[tuple[str, int]]) -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "repo"
        session = _example(root)
        session.load()
        for operation, n in steps:
            _edit(root, session, operation, n)
            _same_as_fresh(session)


def test_the_example_is_untouched() -> None:
    assert not (EXAMPLE.parent / "src" / "quakelog" / "extra_0.py").exists()


def test_synthetic_projects_are_deterministic(tmp_path: Path) -> None:
    from synthetic import synthetic_project

    first = synthetic_project(tmp_path / "a", 60, seed=7)
    second = synthetic_project(tmp_path / "b", 60, seed=7)
    for name in ("elements", "ports", "connections"):
        path = Path("model") / f"{name}.toml"
        assert (first / path).read_bytes() == (second / path).read_bytes()
    findings = api.open_project(tmp_path / "a", tmp_path / "packs").load().findings
    assert not [f for f in findings if str(f.severity) == "error"]
