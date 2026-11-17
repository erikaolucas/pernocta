"""The authoring commands (cli.md §5.7), through Click's test runner."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import Result

from pernocta import api
from pernocta.store import ModelStore
from tests.support import PACKS
from tests.support.cli import ok, run


def _created(result: Result) -> str:
    return json.loads(result.stdout)["created"][0]["id"]


def _record(repo: Path, ref: str) -> dict[str, object]:
    return api.open_project(repo, PACKS).get(ref, depth=0).record


def test_elements(repo: Path) -> None:
    added = ok(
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
    ok(repo, "element", "edit", "quakelog.parser", "--name", "reader", "--satisfies", "R-EY9YGQ5V")
    ok(repo, "element", "bind", "quakelog.reader", "python:quakelog.reader", "path:src/x.py")
    ok(repo, "element", "bind", "quakelog.reader", "path:src/x.py", "--remove")
    record = _record(repo, "quakelog.reader")
    assert record["binds"] == ["python:quakelog.reader"]
    assert record["satisfies"] == ["R-EY9YGQ5V"]
    assert record["kinds"] == {"exact": ["c4.component"]}
    # The requirement's generated block now lists it.
    requirement = repo / "pernocta" / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    assert "reader (c4.component)" in requirement.read_text("utf-8")

    ok(repo, "element", "move", "quakelog.reader", "--top-level")
    assert api.open_project(repo, PACKS).resolve("reader").path == "reader"
    ok(repo, "element", "move", "reader", "--parent", "quakelog")
    assert run(repo, "element", "move", "quakelog.reader").exit_code == 2

    unset = ok(repo, "element", "edit", "quakelog.reader", "--unset", "satisfies")
    assert "updated element quakelog.reader" in unset.stdout
    removed = ok(repo, "element", "remove", "quakelog.reader")
    assert removed.stdout.startswith("removed element quakelog.reader")


def test_ports_links_and_invariants(repo: Path) -> None:
    a = _created(ok(repo, "element", "add", "a", "--parent", "quakelog", "--format", "json"))
    b = _created(ok(repo, "element", "add", "b", "--parent", "quakelog", "--format", "json"))
    out = ok(repo, "port", "add", "quakelog.a", "out", "--produces", "--kind", "python.call")
    assert "created port quakelog.a:out" in out.stdout
    ok(repo, "port", "add", "quakelog.b", "in", "--consumes", "--kind", "python.call")
    assert run(repo, "port", "add", "quakelog.b", "x").exit_code == 2  # no direction
    linked = ok(repo, "link", "quakelog.a:out", "quakelog.b:in", "--kind", "python.call")
    assert "created connection" in linked.stdout
    invariant = ok(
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
    ok(repo, "invariant", "remove", result["created"][0]["id"])

    model = ModelStore(repo / "pernocta").load().model
    assert len([c for c in model.connections.values() if c.to_port in model.ports_of(b)]) == 1
    ok(repo, "unlink", "quakelog.a:out", "quakelog.b:in")
    model = ModelStore(repo / "pernocta").load().model
    assert not [c for c in model.connections.values() if c.to_port in model.ports_of(b)]
    assert run(repo, "unlink", "quakelog.a:out", "quakelog.b:in").exit_code == 2
    ok(repo, "port", "edit", "quakelog.a:out", "--name", "result", "--type", "messaging.request")
    ok(repo, "port", "remove", "quakelog.a:result")
    ok(repo, "element", "remove", a)


def test_refusals_exit_2(repo: Path) -> None:
    refused = run(repo, "element", "remove", "quakelog")
    assert refused.exit_code == 2
    assert "can't be removed" in refused.stderr
    as_json = json.loads(run(repo, "element", "remove", "quakelog", "--format", "json").stdout)
    assert as_json["error"]["type"] == "InvalidChange"
    bad = run(repo, "element", "add", "x", "--fields", "[1]")
    assert bad.exit_code == 2
    fields = ok(repo, "element", "add", "x", "--fields", '{"phases": ["run"]}', "--format", "json")
    assert json.loads(fields.stdout)["files"] == ["model/elements.toml"]


def test_templates_context(repo: Path) -> None:
    added = ok(repo, "element", "add", "worker", "--context", "custom:workers", "--format", "json")
    worker = _created(added)
    assert json.loads(added.stdout)["created"][0]["context"] == "custom"
    ok(repo, "port", "add", worker, "jobs", "--consumes", "--context", "custom")
    assert (repo / "pernocta" / "templates" / "workers" / "ports.toml").is_file()


def test_template_use(repo: Path) -> None:
    reporter = _created(
        ok(repo, "element", "add", "reporter", "--parent", "quakelog", "--format", "json")
    )
    used = ok(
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
    copied = ok(repo, "template", "use", "custom:call", "--copy", "--format", "json")
    assert len(json.loads(copied.stdout)["created"]) == 5  # two elements, ports, a connection
    assert run(repo, "template", "use", "custom:call", "--as", "caller").exit_code == 2


def test_an_invariant_over_a_kind(repo: Path) -> None:
    # ADR 0034 §3: `kind:<element kind>` selects every element of the kind, as written.
    added = ok(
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
    unknown = ok(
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
