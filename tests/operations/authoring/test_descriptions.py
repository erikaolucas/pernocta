"""Descriptions (ADR 0033): prose on records, stored and shown, and read by no check."""

from __future__ import annotations

import pytest

from pernocta import api
from pernocta.operations.authoring.work import create, update, use_template
from tests.support import PERSON
from tests.support.cli import ok
from tests.support.records import canonical

TEXT = 'Turns raw "feed" lines into events.\nOne event a line.'


def test_written_on_one_line_and_read_back(example: api.Session) -> None:
    before = {f.code for f in example.load().findings}
    parser = create(
        example, "element", {"name": "parser", "parent": "quakelog", "description": TEXT}
    ).created[0]
    elements = (example.dir / "model" / "elements.toml").read_text("utf-8")
    assert 'description = "Turns raw \\"feed\\" lines into events.\\nOne event a line."' in elements
    assert canonical(example)
    assert example.get(parser.id, depth=0).record["description"] == TEXT
    # Nothing checks it, so it adds no finding.
    assert {f.code for f in example.load().findings} == before
    # Lists carry it, and `query` matches it.
    (found,) = example.list("element", query='raw "FEED"').items
    assert (found["id"], found["description"]) == (parser.id, TEXT)
    update(example, parser.id, unset=["description"])
    assert "description" not in example.get(parser.id, depth=0).record


def test_every_record_type_but_instances(example: api.Session) -> None:
    port = create(
        example,
        "port",
        {
            "element": "quakelog.sync",
            "name": "done",
            "direction": "produces",
            "description": "Says a run finished.",
        },
    ).created[0]
    cli = create(
        example,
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
        created = create(example, record_type, fields).created[0]
        key = created.id if record_type != "type" else "type:custom.count"
        assert example.get(key, depth=0).record["description"] == fields["description"]
    with pytest.raises(api.UsageError, match="description"):
        create(example, "instance", {"template": "custom:call", "description": "No."})


def test_an_image_starts_with_its_template_records(example: api.Session) -> None:
    worker = create(
        example,
        "element",
        {"name": "worker", "description": "Does one job from the queue."},
        context="custom:workers",
    ).created[0]
    create(
        example,
        "port",
        {
            "element": worker.id,
            "name": "job",
            "direction": "consumes",
            "description": "The job to do.",
        },
        context="custom",
    )
    used = use_template(example, "custom:workers", parent="quakelog", actor=PERSON)
    image = next(r for r in used.created if r.record_type == "element")
    port = next(r for r in used.created if r.record_type == "port")
    assert example.get(image.id, depth=0).record["description"] == "Does one job from the queue."
    assert example.get(port.id, depth=0).record["description"] == "The job to do."
    # Free to change: conformance doesn't compare it.
    changed = update(example, image.id, {"description": "Runs imports."})
    assert not changed.findings_added


def test_the_cli(example: api.Session) -> None:
    root = example.dir.parent
    ok(root, "element", "add", "lexer", "--parent", "quakelog", "--description", "Splits.")
    assert example.get("quakelog.lexer", depth=0).record["description"] == "Splits."
