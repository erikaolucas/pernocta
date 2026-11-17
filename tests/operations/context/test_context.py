"""`context_for_change` (api.md §4.16, ADR 0028 §2): what a change needs, bounded in size."""

from __future__ import annotations

import json

import pytest

from pernocta import api
from pernocta.api.reading import scope
from pernocta.operations.context import text as context_text
from pernocta.operations.context.work import context_for_change
from pernocta.views import drawn
from tests.support import PACKS
from tests.support.cli import run
from tests.support.records import add, change

SYNC = "E-4V92381F"


def _paths(refs: list[dict[str, str]]) -> list[str]:
    return [r["path"] or r["id"] for r in refs]


def test_an_element(example: api.Session) -> None:
    result = context_for_change(example, "quakelog.sync")
    assert result.requirement is None and result.omitted == ()
    (sync,) = result.elements
    assert sync["ref"]["id"] == SYNC and sync["parent"]["path"] == "quakelog"
    assert sync["record"]["name"] == "sync"
    # Requirements are links: a file and sections, never their text.
    (requirement,) = sync["requirements"]
    assert requirement == {
        "id": "R-EY9YGQ5V",
        "uri": "pernocta://requirement/R-EY9YGQ5V",
        "title": "Fetch all events in a time window into the local database",
        "kind": "functional",
        "file": "requirements/R-EY9YGQ5V-fetch-window.md",
        "sections": [],
    }
    # sync names no invariant, but carries triggers, so the trigger invariant's paths could
    # pass through it.
    (invariant,) = sync["invariants"]
    assert invariant["statement"] == (
        "Nothing in quakelog.database reaches quakelog.cli along `trigger` connections."
    )
    assert (invariant["relation"], invariant["status"]) == ("same graph", "holds")
    ports = {p["ref"]["path"]: _paths([c["peer"] for c in p["connections"]]) for p in sync["ports"]}
    assert ports == {
        "quakelog.sync:fetch": ["quakelog.fetcher:query"],
        "quakelog.sync:run_fetch": ["quakelog.cli:run"],
        "quakelog.sync:write": ["quakelog.event_store:upsert"],
    }
    assert _paths([n["ref"] for n in sync["neighbours"]]) == [
        "quakelog.cli",
        "quakelog.event_store",
        "quakelog.fetcher",
    ]
    (code,) = sync["code"]
    (location,) = code["locations"]
    assert (location["file"], location["kind"]) == ("src/quakelog/sync.py", "module")
    assert location["range"]["start"]["line"] == 1
    assert sorted((t["template"], t["instance"]) for t in sync["templates"]) == [
        ("custom:call", "T-3MCS7Q1A"),
        ("custom:call", "T-3MCS7Q1B"),
        ("custom:call", "T-3MCS7Q1C"),
    ]
    # The findings `check quakelog.sync` reports: those on records within its scope.
    project = example.load()
    within = scope(project, example.resolve("quakelog.sync"))
    scoped = {f.location.record for f in project.findings if f.location.record in within}
    assert {f["location"]["record"] for f in sync["findings"]} == scoped
    assert result.size == len(json.dumps(result.body(), ensure_ascii=False))


def test_an_invariant_that_names_it_and_is_violated(example: api.Session) -> None:
    database = add(
        example,
        "port",
        {
            "element": "quakelog.database",
            "name": "notify",
            "direction": "produces",
            "kinds": {"exact": ["trigger"]},
        },
    )
    cli = add(
        example,
        "port",
        {
            "element": "quakelog.cli",
            "name": "alerts",
            "direction": "consumes",
            "kinds": {"exact": ["trigger"]},
        },
    )
    add(example, "connection", {"from": database, "to": cli, "kinds": {"exact": ["trigger"]}})
    (cli_context,) = context_for_change(example, "quakelog.cli").elements
    (invariant,) = cli_context["invariants"]
    assert (invariant["relation"], invariant["status"]) == ("names it", "violated")
    assert any(f["code"] == "G10" for f in cli_context["findings"])


def test_a_requirement_and_a_view(example: api.Session) -> None:
    result = context_for_change(example, "R-EY9YGQ5V")
    assert result.requirement is not None
    assert [s["slug"] for s in result.requirement["sections"]] == ["acceptance-criteria"]
    assert "text" not in json.dumps(result.requirement).replace('"text": "Acceptance', "")
    model = api.open_project(example.dir.parent, PACKS).load().project.model  # pyright: ignore[reportPrivateUsage]
    satisfying = sorted(
        e.id
        for e in model.elements.values()
        if any(s.startswith("R-EY9YGQ5V") for s in e.satisfies)
    )
    assert [e["ref"]["id"] for e in result.elements] == satisfying
    view = context_for_change(example, "view:context", 200_000)
    assert {e["ref"]["id"] for e in view.elements} == drawn(model, model.views["V-ZGK2HC7T"])


def test_the_limit(example: api.Session) -> None:
    whole = context_for_change(example, "view:context", 200_000)
    assert whole.omitted == ()
    for limit in (4_000, 8_000, 16_000):
        cut = context_for_change(example, "view:context", limit)
        assert cut.size <= limit
        assert cut.size == len(json.dumps(cut.body(), ensure_ascii=False))
        assert cut.omitted
        # What a cut result holds comes first in the whole one.
        kept = [e["ref"]["id"] for e in cut.elements]
        assert kept == [e["ref"]["id"] for e in whole.elements][: len(kept)]
        left = [o for o in cut.omitted if o["what"] == "elements"]
        if left:
            listed = [r["id"] for r in left[0]["refs"]]
            assert kept + listed == [e["ref"]["id"] for e in whole.elements]
    # The first element's record is always there, even when it can't fit.
    tight = context_for_change(example, "quakelog", 2_000)
    assert tight.elements[0]["record"]["name"] == "quakelog"


def test_refusals(example: api.Session) -> None:
    with pytest.raises(api.UsageError, match="2000 characters or more"):
        context_for_change(example, "quakelog.sync", 100)
    with pytest.raises(api.UsageError, match="not a port"):
        context_for_change(example, "quakelog.sync:fetch")
    with pytest.raises(api.UsageError, match="model's elements"):
        context_for_change(example, "custom:E-6Q2CA7KX")
    with pytest.raises(api.UnknownReference):
        context_for_change(example, "quakelog.nothing")


def test_the_cli(example: api.Session) -> None:
    root = example.dir.parent
    shown = run(root, "context", "quakelog.sync")
    assert shown.exit_code == 0, shown.output
    lines = shown.stdout.splitlines()
    assert lines[0] == "context for element quakelog.sync (E-4V92381F): 1 element"
    assert (
        "  [holds] Nothing in quakelog.database reaches quakelog.cli along `trigger` "
        "connections. (I-4K7Q9MZ2, same graph)"
    ) in lines
    assert any("R-EY9YGQ5V (functional): Fetch all events" in line for line in lines)
    assert "    to quakelog.fetcher:query (P-4XWX1WD3)" in lines
    as_json = run(root, "context", "R-EY9YGQ5V", "--format", "json")
    assert json.loads(as_json.stdout)["requirement"]["id"] == "R-EY9YGQ5V"


def test_an_invariant_over_a_kind(example: api.Session) -> None:
    # ADR 0034 §3: an invariant over a kind names every element of it.
    created = add(
        example,
        "invariant",
        {
            "kind": "trigger",
            "shape": "no_path",
            "from": ["kind:c4.component"],
            "to": ["quakelog.cli"],
        },
    )
    (cli_context,) = context_for_change(example, "quakelog.cli").elements
    statements = [i["statement"] for i in cli_context["invariants"] if i["relation"] == "names it"]
    assert any("every element of kind `c4.component`" in s for s in statements)
    assert example.get(created).neighbourhood["from"] == [{"kind": "c4.component"}]


def test_descriptions(example: api.Session) -> None:
    change(example, "quakelog.fetcher", description="Asks the feed for events.")
    change(example, "quakelog.fetcher:query", description="A time window, in UTC.")
    result = context_for_change(example, "quakelog.sync")
    (sync,) = result.elements
    (fetcher,) = [n for n in sync["neighbours"] if n["ref"]["path"] == "quakelog.fetcher"]
    assert fetcher["description"] == "Asks the feed for events."
    (query,) = [p for p in fetcher["ports"] if p["ref"]["path"] == "quakelog.fetcher:query"]
    assert query["description"] == "A time window, in UTC."
    lines = context_text.context_lines(result, lambda f: f.message, example.dir, example.dir)
    assert any(
        line.startswith("  quakelog.fetcher (") and line.endswith(": Asks the feed for events.")
        for line in lines
    )
    assert any(line.endswith(": A time window, in UTC.") for line in lines)
