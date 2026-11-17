"""The authoring commands (cli.md §5.7), through Click's test runner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from conftest import REPO, copy_example

from pernocta.cli import main
from pernocta.store import ModelStore

PACKS = REPO / "tests" / "packs" / "quakelog"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    copy_example(root)
    assert _run(root, "pack", "lock").exit_code == 0
    return root


def _run(where: Path, *args: str) -> Result:
    return CliRunner().invoke(
        main, ["-C", str(where), "--packs-dir", str(PACKS), *args], env={"NO_COLOR": "1"}
    )


def _ok(where: Path, *args: str) -> Result:
    result = _run(where, *args)
    assert result.exit_code == 0, result.output
    return result


def _created(result: Result) -> str:
    return json.loads(result.stdout)["created"][0]["id"]


def test_elements(repo: Path) -> None:
    added = _ok(
        repo,
        "element",
        "add",
        "parser",
        "--parent",
        "quakelog",
        "--kind",
        "c4.component",
        "--lifecycle-status",
        "design",
    )
    assert added.stdout.startswith("created element quakelog.parser (E-")
    assert "wrote model/elements.toml" in added.stderr
    _ok(repo, "element", "edit", "quakelog.parser", "--name", "reader", "--satisfies", "R-EY9YGQ5V")
    _ok(repo, "element", "bind", "quakelog.reader", "python:quakelog.reader", "path:src/x.py")
    _ok(repo, "element", "bind", "quakelog.reader", "path:src/x.py", "--remove")
    shown = json.loads(_ok(repo, "show", "quakelog.reader", "--format", "json").stdout)
    record = shown["record"]
    assert record["binds"] == ["python:quakelog.reader"]
    assert record["satisfies"] == ["R-EY9YGQ5V"]
    assert record["kinds"] == {"exact": ["c4.component"]}
    # The requirement's generated block now lists it.
    requirement = repo / "pernocta" / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    assert "reader (c4.component)" in requirement.read_text("utf-8")

    _ok(repo, "element", "move", "quakelog.reader", "--top-level")
    assert _ok(repo, "show", "reader").stdout.startswith("element reader (")
    _ok(repo, "element", "move", "reader", "--parent", "quakelog")
    assert _run(repo, "element", "move", "quakelog.reader").exit_code == 2

    unset = _ok(repo, "element", "edit", "quakelog.reader", "--unset", "satisfies")
    assert "updated element quakelog.reader" in unset.stdout
    removed = _ok(repo, "element", "remove", "quakelog.reader")
    assert removed.stdout.startswith("removed element quakelog.reader")


def test_ports_links_and_invariants(repo: Path) -> None:
    a = _created(_ok(repo, "element", "add", "a", "--parent", "quakelog", "--format", "json"))
    b = _created(_ok(repo, "element", "add", "b", "--parent", "quakelog", "--format", "json"))
    out = _ok(repo, "port", "add", "quakelog.a", "out", "--produces", "--kind", "python.call")
    assert "created port quakelog.a:out" in out.stdout
    _ok(repo, "port", "add", "quakelog.b", "in", "--consumes", "--kind", "python.call")
    assert _run(repo, "port", "add", "quakelog.b", "x").exit_code == 2  # no direction
    linked = _ok(repo, "link", "quakelog.a:out", "quakelog.b:in", "--kind", "python.call")
    assert "created connection" in linked.stdout
    invariant = _ok(
        repo,
        "invariant",
        "add",
        "python.call",
        "--shape",
        "no_path",
        "--from",
        "quakelog.a",
        "--to",
        "quakelog.b",
        "--format",
        "json",
    )
    result = json.loads(invariant.stdout)
    # The connection is a path from a to b: the new invariant is violated (G10).
    assert "G10" in [f["code"] for f in result["findings_added"]]
    _ok(repo, "invariant", "remove", result["created"][0]["id"])

    model = ModelStore(repo / "pernocta").load().model
    assert len([c for c in model.connections.values() if c.to_port in model.ports_of(b)]) == 1
    _ok(repo, "unlink", "quakelog.a:out", "quakelog.b:in")
    model = ModelStore(repo / "pernocta").load().model
    assert not [c for c in model.connections.values() if c.to_port in model.ports_of(b)]
    assert _run(repo, "unlink", "quakelog.a:out", "quakelog.b:in").exit_code == 2
    _ok(repo, "port", "edit", "quakelog.a:out", "--name", "result", "--type", "messaging.request")
    _ok(repo, "port", "remove", "quakelog.a:result")
    _ok(repo, "element", "remove", a)


def test_refusals_exit_2(repo: Path) -> None:
    refused = _run(repo, "element", "remove", "quakelog")
    assert refused.exit_code == 2
    assert "can't be removed" in refused.stderr
    as_json = json.loads(_run(repo, "element", "remove", "quakelog", "--format", "json").stdout)
    assert as_json["error"]["type"] == "InvalidChange"
    bad = _run(repo, "element", "add", "x", "--fields", "[1]")
    assert bad.exit_code == 2
    fields = _ok(repo, "element", "add", "x", "--fields", '{"phases": ["run"]}', "--format", "json")
    assert json.loads(fields.stdout)["files"] == ["model/elements.toml"]


def test_templates_context(repo: Path) -> None:
    added = _ok(repo, "element", "add", "worker", "--context", "custom:workers", "--format", "json")
    worker = _created(added)
    assert json.loads(added.stdout)["created"][0]["context"] == "custom"
    _ok(repo, "port", "add", worker, "jobs", "--consumes", "--context", "custom")
    assert (repo / "pernocta" / "templates" / "workers" / "ports.toml").is_file()


def test_template_use(repo: Path) -> None:
    reporter = _created(
        _ok(repo, "element", "add", "reporter", "--parent", "quakelog", "--format", "json")
    )
    used = _ok(
        repo,
        "template",
        "use",
        "custom:call",
        "--parent",
        "quakelog",
        "--as",
        f"caller={reporter}",
    )
    assert used.stdout.startswith("created instance T-")
    assert "created element quakelog.callee (E-" in used.stdout
    assert f"updated element quakelog.reporter ({reporter})" in used.stdout
    copied = _ok(repo, "template", "use", "custom:call", "--copy", "--format", "json")
    assert len(json.loads(copied.stdout)["created"]) == 5  # two elements, ports, a connection
    assert _run(repo, "template", "use", "custom:call", "--as", "caller").exit_code == 2


def test_an_invariant_over_a_kind(repo: Path) -> None:
    # ADR 0034 §3: `kind:<element kind>` selects every element of the kind, as written.
    added = _ok(
        repo,
        "invariant",
        "add",
        "trigger",
        "--shape",
        "no_path",
        "--from",
        "kind:c4.component",
        "--to",
        "kind:c4.component",
        "--format",
        "json",
    )
    key = _created(added)
    model = ModelStore(repo / "pernocta").load().model
    assert model.invariants[key].from_refs == frozenset({"kind:c4.component"})
    assert '"kind:c4.component"' in (repo / "pernocta" / "model" / "invariants.toml").read_text()
    unknown = _ok(
        repo,
        "invariant",
        "add",
        "trigger",
        "--shape",
        "no_path",
        "--from",
        "kind:c4.no_such_kind",
        "--to",
        "quakelog.cli",
        "--format",
        "json",
    )
    assert "D7" in [f["code"] for f in json.loads(unknown.stdout)["findings_added"]]
