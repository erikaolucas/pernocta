"""Descriptions (ADR 0033): prose on records, stored and shown, and read by no check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import REPO, copy_example

from pernocta import api, text
from pernocta.cli import main

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
TEXT = 'Turns raw "feed" lines into events.\nOne event a line.'


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    copy_example(root)
    session = api.open_project(root, PACKS)
    session.lock(PERSON)
    return session


def test_written_on_one_line_and_read_back(example: api.Session) -> None:
    before = {f.code for f in example.check().findings}
    parser = example.create(
        "element", {"name": "parser", "parent": "quakelog", "description": TEXT}
    ).created[0]
    elements = (example.dir / "model" / "elements.toml").read_text("utf-8")
    assert 'description = "Turns raw \\"feed\\" lines into events.\\nOne event a line."' in elements
    assert example.format(check_only=True).canonical
    assert example.get(parser.id, depth=0).record["description"] == TEXT
    # Nothing checks it, so it adds no finding.
    assert {f.code for f in example.check().findings} == before
    # Lists carry it, and `query` matches it.
    (found,) = example.list("element", query='raw "FEED"').items
    assert (found["id"], found["description"]) == (parser.id, TEXT)
    example.update(parser.id, unset=["description"])
    assert "description" not in example.get(parser.id, depth=0).record


def test_every_record_type_but_instances(example: api.Session) -> None:
    port = example.create(
        "port",
        {
            "element": "quakelog.sync",
            "name": "done",
            "direction": "produces",
            "description": "Says a run finished.",
        },
    ).created[0]
    cli = example.create(
        "port",
        {"element": "quakelog.cli", "name": "finished", "direction": "consumes"},
    ).created[0]
    for record_type, fields in (
        ("connection", {"from": port.id, "to": cli.id, "description": "Ends the run."}),
        ("view", {"name": "runs", "description": "Who starts a run, and who hears its end."}),
        ("type", {"name": "custom.count", "refines": ["any"], "description": "How many."}),
        (
            "invariant",
            {
                "kind": "trigger",
                "shape": "no_cycle",
                "within": ["quakelog"],
                "description": "A run never starts itself.",
            },
        ),
    ):
        created = example.create(record_type, fields).created[0]
        key = created.id if record_type != "type" else "type:custom.count"
        assert example.get(key, depth=0).record["description"] == fields["description"]
    with pytest.raises(api.UsageError, match="description"):
        example.create("instance", {"template": "custom:call", "description": "No."})


def test_shown_in_the_context_for_a_change(example: api.Session) -> None:
    example.update("quakelog.fetcher", {"description": "Asks the feed for events."})
    example.update("quakelog.fetcher:query", {"description": "A time window, in UTC."})
    result = example.context_for_change("quakelog.sync")
    (sync,) = result.elements
    (fetcher,) = [n for n in sync["neighbours"] if n["ref"]["path"] == "quakelog.fetcher"]
    assert fetcher["description"] == "Asks the feed for events."
    (query,) = [p for p in fetcher["ports"] if p["ref"]["path"] == "quakelog.fetcher:query"]
    assert query["description"] == "A time window, in UTC."
    lines = text.context_lines(result, lambda f: f.message, example.dir, example.dir)
    assert any(
        line.startswith("  quakelog.fetcher (") and line.endswith(": Asks the feed for events.")
        for line in lines
    )
    assert any(line.endswith(": A time window, in UTC.") for line in lines)


def test_an_image_starts_with_its_template_records(example: api.Session) -> None:
    worker = example.create(
        "element",
        {"name": "worker", "description": "Does one job from the queue."},
        context="custom:workers",
    ).created[0]
    example.create(
        "port",
        {
            "element": worker.id,
            "name": "job",
            "direction": "consumes",
            "description": "The job to do.",
        },
        context="custom",
    )
    used = example.use_template("custom:workers", parent="quakelog", actor=PERSON)
    image = next(r for r in used.created if r.record_type == "element")
    port = next(r for r in used.created if r.record_type == "port")
    assert example.get(image.id, depth=0).record["description"] == "Does one job from the queue."
    assert example.get(port.id, depth=0).record["description"] == "The job to do."
    # Free to change: conformance doesn't compare it.
    changed = example.update(image.id, {"description": "Runs imports."})
    assert not changed.findings_added


def test_the_cli(example: api.Session) -> None:
    runner = CliRunner()
    root = example.dir.parent
    base = ["-C", str(root), "--packs-dir", str(PACKS)]
    added = runner.invoke(
        main,
        [*base, "element", "add", "lexer", "--parent", "quakelog", "--description", "Splits."],
    )
    assert added.exit_code == 0, added.output
    shown = runner.invoke(main, [*base, "show", "quakelog.lexer", "--format", "json"])
    assert json.loads(shown.stdout)["record"]["description"] == "Splits."
