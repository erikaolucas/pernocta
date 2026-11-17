"""The core API, version 0 (docs/spec/api.md), on the example project and fresh ones."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import REPO, copy_example, locked

from pernocta import api
from pernocta.mcpserver.resources import read as read_resource
from pernocta.operations.check.work import check
from pernocta.operations.format import work as format_work
from pernocta.operations.format.work import format as format_project
from pernocta.operations.packs.work import lock
from pernocta.operations.packs.work import packs as pack_status

PACKS = REPO / "tests" / "packs" / "quakelog"


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    copy_example(root)
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def test_finding_the_project(tmp_path: Path) -> None:
    api.init(tmp_path)
    deep = tmp_path / "src" / "deep"
    deep.mkdir(parents=True)
    assert api.open_project(deep).dir == tmp_path / "pernocta"
    assert api.open_project(tmp_path / "pernocta").dir == tmp_path / "pernocta"
    elsewhere = tmp_path.parent / f"{tmp_path.name}-other"
    elsewhere.mkdir()
    with pytest.raises(api.ProjectNotFound) as raised:
        api.open_project(elsewhere)
    assert raised.value.to_json()["error"]["type"] == "ProjectNotFound"


def test_init(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("an existing repository\n", encoding="utf-8")
    result = api.init(tmp_path, "quakelog", api.Actor("person", "tester"))
    assert result.to_json() == {
        "api": 0,
        "written": [
            "pernocta/pernocta.toml",
            "pernocta/.gitignore",
            "pernocta/model",
            "pernocta/packs.lock",
        ],
    }
    assert 'name = "quakelog"' in (tmp_path / "pernocta" / "pernocta.toml").read_text()
    assert check(api.open_project(tmp_path)).to_json() == {
        "api": 0,
        "findings": [],
        "counts": {"error": 0, "warning": 0, "info": 0},
    }
    with pytest.raises(api.AlreadyExists):
        api.init(tmp_path)
    with pytest.raises(api.UsageError):
        api.init(tmp_path / "other", "Not Snake")


def test_references(example: api.Session) -> None:
    assert example.resolve("quakelog.sync").to_json() == {
        "api": 0,
        "ref": "quakelog.sync",
        "id": "E-4V92381F",
        "record_type": "element",
        "context": "model",
        "path": "quakelog.sync",
    }
    # Any case, and the Crockford aliases (L reads as 1).
    assert example.resolve("e-4v9238lf").id == "E-4V92381F"
    assert example.resolve("t-3mcs7q1a").record_type == "instance"
    assert example.resolve("quakelog.sync:fetch").id == "P-KPNN8NSW"
    template = example.resolve("custom:E-6Q2CA7KX")
    assert (template.context, template.path) == ("custom", "call.caller")
    assert example.resolve("C-G315S0ZT").path is None
    for bad, looked_for in (
        ("quakelog.nothing", "no element 'nothing' in quakelog"),
        ("quakelog.sync:nothing", "no port 'nothing' on quakelog.sync"),
        ("E-ZZZZZZZZ", "no element E-ZZZZZZZZ in the model"),
        ("absent:E-ZZZZZZZZ", "no template context 'absent'"),
    ):
        with pytest.raises(api.UnknownReference) as raised:
            example.resolve(bad)
        assert raised.value.looked_for == looked_for


def test_check_scopes_and_filters(example: api.Session) -> None:
    everything = check(example)
    assert not everything.failed
    assert everything.to_json()["counts"] == {"error": 0, "warning": 12, "info": 9}
    scoped = check(example, ["quakelog.sync"])
    assert {f.location.record for f in scoped.findings} == {
        "C-E1KWA3JN",
        "C-KQBMMYT2",
        "C-Z7X2D8M4",
    }
    assert {f.code for f in check(example, select={"G6"}).findings} == {"G6"}
    assert "K11" not in {f.code for f in check(example, ignore={"K11", "K13"}).findings}


def test_get(example: api.Session) -> None:
    result = example.get("quakelog.sync").to_json()
    assert result["ref"]["id"] == "E-4V92381F"
    assert result["record"]["binds"] == ["python:quakelog.sync"]
    near = result["neighbourhood"]
    assert near["parent"]["path"] == "quakelog"
    fetch = next(p for p in near["ports"] if p["ref"]["path"] == "quakelog.sync:fetch")
    assert fetch["connections"][0]["peer"]["path"] == "quakelog.fetcher:query"
    assert {t["of"]["id"] for t in near["templates"]} == {"E-6Q2CA7KX", "E-6Q2CA7KY"}
    assert near["requirements"] == [
        {"ref": "R-EY9YGQ5V", "uri": "pernocta://requirement/R-EY9YGQ5V"}
    ]
    (code,) = near["code"]
    assert (code["binding"], code["resolves"]) == ("python:quakelog.sync", "yes")
    (module,) = code["locations"]
    assert (module["file"], module["kind"]) == ("src/quakelog/sync.py", "module")
    assert example.get("quakelog.sync", depth=0).neighbourhood == {}
    # An output's composed relation, definite and possible (ADR 0018).
    results = example.get("P-W4C2CD3J").to_json()["neighbourhood"]["affected_by"]
    assert results == {
        "data": {"definite": ["P-QK3RZN04", "unmodelled"], "possible": ["P-QK3RZN04", "unmodelled"]}
    }
    # A template record: its images; an instance: every image in it.
    caller = example.get("custom:E-6Q2CA7KX").to_json()["neighbourhood"]["images"]
    assert {(i["ref"]["path"], i["instance"]) for i in caller} == {
        ("quakelog.sync", "T-3MCS7Q1B"),
        ("quakelog.sync", "T-3MCS7Q1C"),
        ("quakelog.cli", "T-3MCS7Q1A"),
    }
    instance = example.get("T-3MCS7Q1A").to_json()["neighbourhood"]["images"]
    assert {i["ref"]["id"] for i in instance} == {
        "E-C1T3GKQ2",
        "E-4V92381F",
        "P-19JQ1FRH",
        "P-RWHRNVST",
        "C-Z7X2D8M4",
    }
    deep = example.get("quakelog", depth=2).to_json()["neighbourhood"]["children"]
    assert all("children" in child for child in deep)


def test_code_locations_for_path_bindings(tmp_path: Path) -> None:
    api.init(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (tmp_path / "pernocta" / "model" / "elements.toml").write_text(
        "# pernocta model file. Written by pernocta; do not edit by hand (ADR 0010).\n"
        "# Format: docs/spec/record-format.md, version 1.\n\n"
        '[[element]]\nid = "E-AAAAAAAA"\nname = "app"\nbinds = [\n  "path:src/*.py",\n]\n',
        encoding="utf-8",
    )
    [code] = api.open_project(tmp_path).get("app").neighbourhood["code"]
    [location] = code["locations"]
    assert location["file"] == "src/app.py"
    assert location["uri"].startswith("file://") and location["uri"].endswith("/src/app.py")


def test_list_pages(example: api.Session) -> None:
    first = example.list("element", limit=5)
    assert len(first.items) == 5 and first.next is not None
    rest = example.list("element", cursor=first.next, limit=100)
    assert rest.next is None
    ids = [i["id"] for i in (*first.items, *rest.items)]
    assert ids == sorted(ids) and len(ids) == 10
    assert first.items[0]["name"] == "sync"
    templates = example.list("element", context="custom")
    assert {i["name"] for i in templates.items} >= {"caller", "callee", "client", "server"}
    assert len(example.list("instance").items) == 4
    # A query keeps what contains it, in any case, and pages what it keeps.
    found = example.list("element", query="SYNC")
    assert [i["path"] for i in found.items] == ["quakelog.sync"]
    first = example.list("element", query="e", limit=2)
    second = example.list("element", query="e", cursor=first.next, limit=100)
    assert len(first.items) == 2 and first.next == second.items[0]["id"]
    assert example.list("requirement", query="window").items[0]["id"] == "R-EY9YGQ5V"
    assert example.list("element", query="nothing like this").items == ()
    with pytest.raises(api.UsageError):
        example.list("widget")


def test_format(example: api.Session) -> None:
    ports = example.dir / "model" / "ports.toml"
    canonical = ports.read_text(encoding="utf-8")
    ports.write_text(canonical.replace('name = "results"', 'name   =   "results"'), "utf-8")
    checked = format_project(example, check_only=True)
    assert checked.to_json() == {"api": 0, "rewritten": ["model/ports.toml"], "canonical": False}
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


def test_packs(example: api.Session) -> None:
    packs = pack_status(example).to_json()["packs"]
    assert [p["id"] for p in packs] == [
        "c4",
        "git",
        "json",
        "mermaid",
        "messaging",
        "pep440",
        "python",
        "semver",
        "sql",
    ]
    assert all(p["current"] and p["locked"] == "0.1.0" for p in packs)
    result = lock(example, api.Actor("person", "tester"))
    assert not result.changed and len(result.locked) == 9


def test_resources(example: api.Session) -> None:
    element = read_resource(example, "pernocta://element/E-4V92381F")
    assert element.mime_type == "application/json"
    assert json.loads(element.text)["ref"]["path"] == "quakelog.sync"
    instance = json.loads(read_resource(example, "pernocta://instance/T-5WQX2E9N").text)
    assert instance["record"]["template"] == "custom:usgs_fdsn_event"
    template = read_resource(example, "pernocta://template/custom/E-6Q2CA7KX")
    assert json.loads(template.text)["ref"]["context"] == "custom"
    findings = json.loads(read_resource(example, "pernocta://findings").text)
    assert findings["api"] == 0 and "counts" in findings
    requirement = read_resource(example, "pernocta://requirement/R-EY9YGQ5V")
    assert requirement.mime_type == "text/markdown"
    with pytest.raises(api.UnknownReference):
        read_resource(example, "pernocta://requirement/R-0000000Z")
    with pytest.raises(api.UnknownReference):
        read_resource(example, "https://example.com")


def test_a_project_that_cant_load(tmp_path: Path) -> None:
    api.init(tmp_path)
    (tmp_path / "pernocta" / "model" / "elements.toml").write_text("not toml [", "utf-8")
    with pytest.raises(api.ProjectLoadError) as raised:
        check(api.open_project(tmp_path))
    error = raised.value.to_json()["error"]
    assert error["type"] == "ProjectLoadError"
    assert error["problems"][0]["location"]["file"] == "model/elements.toml"


def test_actors() -> None:
    assert api.Actor("agent", "claude-code", "claude-opus-5-5").model == "claude-opus-5-5"
    with pytest.raises(api.UsageError):
        api.Actor("robot", "x")  # type: ignore[arg-type]
