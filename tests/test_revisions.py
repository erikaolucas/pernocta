"""Revisions and watching (api.md §4.13, phase 3 3c)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from conftest import REPO, copy_example, locked

from pernocta import api
from pernocta.api import revisions
from pernocta.operations.authoring.work import update

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    locked(session)
    return session


def _code(session: api.Session) -> Path:
    return session.dir.parent / "src" / "quakelog"


def test_revisions_follow_changes(session: api.Session) -> None:
    first = session.revision()
    assert (first.number, first.files, first.added) == (1, (), ())
    assert session.refresh() is None  # nothing changed

    (_code(session) / "extra.py").write_text("def helper():\n    pass\n", "utf-8")
    code = session.refresh()
    assert code is not None and code.number == 2
    assert code.files == ("../src/quakelog/extra.py",)
    assert [f.code for f in code.findings_added] == ["D4"]
    assert (code.added, code.changed, code.removed) == ((), (), ())

    written = update(session, "quakelog.sync", set={"lifecycle_status": "testing"}, actor=PERSON)
    assert written.revision == 3
    write = session.revision()
    assert write.number == 3
    assert [r.id for r in write.changed] == ["E-4V92381F"]
    assert "model/elements.toml" in write.files

    requirement = session.dir / "requirements" / "R-SXTTFEN4-idempotent-upsert.md"
    requirement.write_text(requirement.read_text("utf-8") + "\n## More\n", "utf-8")
    edited = session.revision()
    assert [(r.id, r.record_type) for r in edited.changed] == [("R-SXTTFEN4", "requirement")]
    assert edited.to_json()["revision"] == 4


def test_a_project_that_stops_loading(session: api.Session) -> None:
    session.revision()
    elements = session.dir / "model" / "elements.toml"
    good = elements.read_text("utf-8")
    elements.write_text("not toml [", "utf-8")
    broken = session.refresh()
    assert broken is not None and not broken.loadable and broken.problems
    assert session.refresh() is None  # the same problems again: no new revision
    with pytest.raises(api.ProjectLoadError):
        session.load()
    elements.write_text(good.replace('name = "decoder"', 'name = "decoder2"'), "utf-8")
    fixed = session.refresh()
    assert fixed is not None and fixed.loadable
    # Compared with the last good load, not with the broken one.
    assert [r.id for r in fixed.changed] == ["E-5F97P994"]


def test_changes_since(session: api.Session, monkeypatch: pytest.MonkeyPatch) -> None:
    session.revision()
    for n in range(3):
        (_code(session) / f"extra_{n}.py").write_text(f"X{n} = 1\n", "utf-8")
        session.refresh()
    assert [r.number for r in session.changes(1).revisions] == [2, 3, 4]
    assert session.changes(4).revisions == ()
    assert session.changes(0).to_json()["current"] == 4

    monkeypatch.setattr(revisions, "HISTORY", 2)
    short = api.open_project(session.dir, PACKS)
    short.revision()
    for n in range(3):
        (_code(session) / f"more_{n}.py").write_text(f"Y{n} = 1\n", "utf-8")
        short.refresh()
    assert short.changes(1).reset
    assert not short.changes(2).reset


def test_watching(session: api.Session) -> None:
    seen: list[api.RevisionResult] = []
    stop = threading.Event()
    started = threading.Event()

    def watch() -> None:
        started.set()
        for revision in session.watch(stop, step_ms=50):
            seen.append(revision)

    thread = threading.Thread(target=watch)
    thread.start()
    started.wait()
    try:
        time.sleep(0.5)  # let the watcher start
        (_code(session) / "watched.py").write_text("def a():\n    pass\n", "utf-8")
        _wait(lambda: any("../src/quakelog/watched.py" in r.files for r in seen))
        # A new directory is watched once a load has read it.
        package = _code(session) / "sub"
        package.mkdir()
        (package / "inner.py").write_text("def b():\n    pass\n", "utf-8")
        _wait(lambda: any("../src/quakelog/sub/inner.py" in r.files for r in seen))
        (package / "inner.py").write_text("def c():\n    pass\n", "utf-8")
        _wait(lambda: sum("../src/quakelog/sub/inner.py" in r.files for r in seen) >= 2)
    finally:
        stop.set()
        thread.join(timeout=10)
    assert not thread.is_alive()
    assert [r.number for r in seen] == sorted({r.number for r in seen})


def _wait(condition: object, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():  # type: ignore[operator]
            return
        time.sleep(0.05)
    raise AssertionError("timed out waiting for a revision")
