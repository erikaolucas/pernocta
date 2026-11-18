"""The project at a git revision (ADR 0029 §1): `Session.at`, and `get` with `<ref>@<rev>`."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from pernocta import api
from pernocta.api import reading
from tests.support import PACKS, commit_all, example_session, locked
from tests.support.records import change


@pytest.fixture
def history(tmp_path: Path) -> tuple[api.Session, str]:
    """The example project, committed; then its working tree describes `quakelog.sync`."""
    session = example_session(tmp_path / "repo")
    first = commit_all(tmp_path / "repo", "first")
    change(session, "quakelog.sync", description="Keeps the catalogue current.")
    return session, first


def test_a_record_as_it_was(history: tuple[api.Session, str]) -> None:
    session, first = history
    now = session.get("quakelog.sync")
    then = session.get("quakelog.sync@HEAD")
    assert now.record["description"] == "Keeps the catalogue current."
    assert "description" not in then.record
    assert then.revision == {"rev": "HEAD", "commit": first}
    assert now.revision is None and "revision" not in now.to_json()
    assert then.to_json()["revision"] == {"rev": "HEAD", "commit": first}
    assert then.headline() == f"element quakelog.sync (E-4V92381F) at HEAD ({first[:12]})"
    assert session.get(f"e-4v92381f@{first[:8]}").record == then.record
    # Code is located in the commit, and has no URI there: the file on disk may differ.
    [code] = then.neighbourhood["code"]
    [location] = code["locations"]
    assert location["file"] == "src/quakelog/sync.py" and location["uri"] is None
    assert session.get("quakelog.sync").neighbourhood["code"][0]["locations"][0]["uri"]


def test_snapshots_are_kept_by_commit(history: tuple[api.Session, str]) -> None:
    session, first = history
    with session.at("HEAD") as one, session.at(first) as two:
        assert one.project is two.project
        assert (one.rev, two.rev, one.commit) == ("HEAD", first, first)
    assert session.load().project.model.elements["E-4V92381F"].description is not None


def test_revisions_that_name_nothing(history: tuple[api.Session, str]) -> None:
    session, _ = history
    for ref in ("quakelog.sync@nothing", "quakelog.sync@HEAD~3"):
        with pytest.raises(api.UsageError, match="names no commit"):
            session.get(ref)
    for ref in ("@HEAD", "quakelog.sync@"):
        with pytest.raises(api.UsageError, match=r"`<ref>@<rev>`"):
            session.get(ref)
    with pytest.raises(api.UsageError, match="only reading one record"):
        reading.resolve(session.load(), "quakelog.sync@HEAD")
    with pytest.raises(api.UnknownReference):
        session.get("quakelog.nothing@HEAD")


def test_a_project_that_doesnt_load_there(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "README.md").write_text("before pernocta\n", "utf-8")
    before = commit_all(root, "before")
    session = example_session(root)
    config = session.dir / "pernocta.toml"
    text = config.read_text("utf-8")
    config.write_text(text.replace('format = "0.18.0"', 'format = "0.16.0"'), "utf-8")
    older = commit_all(root, "an older format")
    config.write_text(text, "utf-8")
    with pytest.raises(api.ProjectLoadError) as raised:
        session.get(f"quakelog.sync@{before}")
    assert str(raised.value).startswith(f"the project can't be loaded at {before}: 1 problem")
    assert "the project isn't in commit" in raised.value.problems[0].message
    with session.at(before) as snapshot:
        assert snapshot.project is None  # a state without the project, for comparing
    with pytest.raises(api.ProjectLoadError) as raised:
        session.get(f"quakelog.sync@{older}")
    assert "format 0.16.0: this pernocta reads only format 0.18.0" in str(raised.value.problems)
    assert session.get("quakelog.sync").record["name"] == "sync"


def test_packs_are_read_from_disk(tmp_path: Path) -> None:
    """The packs directory isn't the commit's, even inside the repository."""
    root = tmp_path / "repo"
    shutil.copytree(PACKS, root / "packs")
    session = api.open_project(example_session(root).dir, root / "packs")
    locked(session)
    commit_all(root, "with packs")
    shutil.rmtree(root / "packs" / "c4")
    with session.at("HEAD") as snapshot:
        codes = {f.code for f in snapshot.loaded(session.dir).findings}
    assert "K10" in codes  # c4 is locked, and no longer installed
