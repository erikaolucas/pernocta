"""Writing records through the API (api.md §4.9): create, update and remove, checked in
memory before anything is written, and refused on files changed meanwhile (§7)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import REPO, copy_example, locked

from pernocta import api
from pernocta.api import writes
from pernocta.operations.authoring.work import create, remove, update, use_template
from pernocta.operations.format.work import format as format_project
from pernocta.store import ModelStore
from pernocta.store.store import StaleFiles

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    copy_example(root)
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def _unchanged_elsewhere(session: api.Session, before: dict[Path, bytes], files: tuple[str, ...]):
    """Only the files the result names changed."""
    after = _snapshot(session)
    changed = {p.as_posix() for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    assert changed == set(files)


def _snapshot(session: api.Session) -> dict[Path, bytes]:
    return {
        p.relative_to(session.dir): p.read_bytes()
        for p in session.dir.rglob("*")
        if p.is_file() and p.name != "packs.lock"
    }


def test_create_resolves_references_and_writes_canonically(example: api.Session) -> None:
    before = _snapshot(example)
    result = create(
        example,
        "element",
        {
            "name": "parser",
            "parent": "quakelog",
            "kinds": {"exact": ["c4.component"]},
            "lifecycle_status": "design",
        },
        actor=PERSON,
    )
    (ref,) = result.created
    assert (ref.record_type, ref.path) == ("element", "quakelog.parser")
    assert result.files == ("model/elements.toml",)
    _unchanged_elsewhere(example, before, result.files)
    record = example.get(ref.id, depth=0).record
    assert record["parent"] == "E-8JRH24SB"
    assert record["lifecycle_status"] == "design"
    assert format_project(example, check_only=True).canonical
    json = result.to_json()
    assert json["api"] == 0 and json["created"][0]["id"] == ref.id

    port = create(
        example, "port", {"element": "quakelog.parser", "name": "text", "direction": "consumes"}
    )
    assert port.created[0].path == "quakelog.parser:text"
    # An output's inputs may be paths too; `unmodelled` stays as it is.
    tree = create(
        example,
        "port",
        {
            "element": "quakelog.parser",
            "name": "tree",
            "direction": "produces",
            "affected_by": {"data": ["quakelog.parser:text", "unmodelled"]},
        },
    ).created[0]
    record = example.get(tree.id, depth=0).record
    assert record["affected_by"] == {"data": sorted([port.created[0].id, "unmodelled"])}
    with pytest.raises(api.UsageError, match="is an element, not port"):
        update(example, tree.id, {"affected_by": {"data": ["quakelog.parser"]}})


def test_findings_added_and_resolved(example: api.Session) -> None:
    created = create(example, "element", {"name": "orphan", "parent": "quakelog"})
    # An element nothing binds or satisfies is not a finding; one with a duplicate name is.
    clash = create(example, "element", {"name": "orphan", "parent": "quakelog"})
    assert [f.code for f in clash.findings_added] == ["S3"]
    renamed = update(example, clash.created[0].id, set={"name": "orphan_two"})
    assert [f.code for f in renamed.findings_resolved] == ["S3"]
    assert created.findings_added == ()


def test_create_refuses_bad_arguments(example: api.Session) -> None:
    with pytest.raises(api.UsageError, match="snake_case"):
        create(example, "element", {"name": "Not Snake"})
    with pytest.raises(api.UsageError, match="assigned by pernocta"):
        create(example, "element", {"id": "E-AAAAAAAA", "name": "x"})
    with pytest.raises(api.UsageError, match="no record type"):
        create(example, "domain", {"name": "custom.thing"})
    with pytest.raises(api.UsageError, match="never writes pack files"):
        create(example, "element", {"name": "x"}, context="testkit")
    with pytest.raises(api.UnknownReference):
        create(example, "port", {"element": "nothing.here", "name": "x", "direction": "produces"})
    with pytest.raises(api.UsageError, match="is a port, not element"):
        create(example, "element", {"name": "x", "parent": "quakelog.sync:fetch"})
    with pytest.raises(api.UsageError, match="unknown field"):
        create(example, "element", {"name": "x", "colour": "red"})


def test_templates_context(example: api.Session) -> None:
    # A new top-level element of the project's templates goes in a template (ADR 0026 §2).
    with pytest.raises(api.UsageError, match="goes in a template"):
        create(example, "element", {"name": "worker"}, context="custom")
    created = create(example, "element", {"name": "worker"}, context="custom:workers")
    ref = created.created[0]
    assert (ref.context, ref.path) == ("custom", "workers.worker")
    assert created.files == ("templates/workers/elements.toml",)
    # Anything else goes with its top-level element.
    child = create(example, "element", {"name": "step", "parent": ref.id}, context="custom")
    assert example.get(f"custom:{child.created[0].id}", depth=0).record["parent"] == ref.id
    assert child.files == ("templates/workers/elements.toml",)
    with pytest.raises(api.UsageError, match="belongs to template workers"):
        create(example, "element", {"name": "s2", "parent": ref.id}, context="custom:call")
    with pytest.raises(api.UsageError, match="don't bind to code"):
        create(
            example, "element", {"name": "bound", "binds": ["path:src"]}, context="custom:workers"
        )
    with pytest.raises(api.UnknownReference, match="in custom's templates"):
        create(example, "element", {"name": "x", "parent": "custom:E-8JRH24SB"}, "custom")


def test_template_entries_are_resolved(example: api.Session) -> None:
    instance = create(example, "instance", {"template": "custom:call"}).created[0]
    assert instance.record_type == "instance"
    image = create(
        example,
        "element",
        {
            "name": "caller",
            "parent": "quakelog",
            "templates": [{"of": "custom:E-6Q2CA7KX", "instance": instance.id.lower()}],
        },
    )
    record = example.get(image.created[0].id, depth=0).record
    assert record["templates"] == [{"of": "custom:E-6Q2CA7KX", "instance": instance.id}]
    got = example.get(instance.id)
    assert got.record == {"id": instance.id, "template": "custom:call"}
    assert [i["ref"]["id"] for i in got.neighbourhood["images"]] == [image.created[0].id]


def test_update(example: api.Session) -> None:
    result = update(
        example, "quakelog.sync", set={"lifecycle_status": "implementation"}, unset=["satisfies"]
    )
    assert result.updated[0].id == "E-4V92381F"
    record = example.get("E-4V92381F", depth=0).record
    assert record["lifecycle_status"] == "implementation"
    assert "satisfies" not in record
    # The requirement it satisfied lists it no more (record-format §7.2).
    assert "requirements/R-EY9YGQ5V-fetch-window.md" in result.files
    with pytest.raises(api.UsageError, match="never changes"):
        update(example, "quakelog.sync", set={"id": "E-AAAAAAAA"})
    with pytest.raises(api.UsageError, match="no field"):
        update(example, "quakelog.sync", unset=["colour"])
    with pytest.raises(api.UsageError, match="both set and unset"):
        update(example, "quakelog.sync", set={"binds": []}, unset=["binds"])


def test_remove_takes_ports_and_connections(example: api.Session) -> None:
    session = example
    fetcher = session.get("quakelog.fetcher")
    ports = {p["ref"]["id"] for p in fetcher.neighbourhood["ports"]}
    with pytest.raises(api.InvalidChange) as refused:
        remove(session, "quakelog")
    # What refers to it (its children's `parent`, here) holds it.
    assert refused.value.problems
    assert all("refers to" in p.message for p in refused.value.problems)
    assert refused.value.to_json()["error"]["type"] == "InvalidChange"
    # Views let go: they only show what exists (ADR 0022 §6, rule 3).
    gone = remove(session, "quakelog.fetcher")
    assert "V-ZGK2HC7T" in {r.id for r in gone.updated}
    assert "E-Z8H0AMQJ" not in session.get("V-ZGK2HC7T", depth=0).record.get("elements", [])
    ports -= {r.id for r in gone.removed}

    leaf = create(session, "element", {"name": "leaf", "parent": "quakelog"}).created[0]
    out = create(session, "port", {"element": leaf.id, "name": "out", "direction": "produces"})
    into = create(
        session, "port", {"element": "quakelog.sync", "name": "leaf_in", "direction": "consumes"}
    )
    link = create(session, "connection", {"from": out.created[0].id, "to": into.created[0].id})
    removed = remove(session, leaf.id)
    assert [r.record_type for r in removed.removed] == ["element", "port", "connection"]
    assert removed.removed[2].id == link.created[0].id
    model = ModelStore(session.dir).load().model
    assert leaf.id not in model.elements and into.created[0].id in model.ports
    assert ports <= set(model.ports)


def test_removing_a_followed_template_record_is_refused(example: api.Session) -> None:
    with pytest.raises(api.InvalidChange) as refused:
        remove(example, "custom:E-6Q2CA7KX")
    # Its images in the model follow it (ADR 0017), as do the images of its ports.
    held = {p.location.record for p in refused.value.problems}
    assert {"E-4V92381F", "E-C1T3GKQ2"} <= held
    assert all(p.location.field == "templates" for p in refused.value.problems)


def test_stale_files_are_never_overwritten(
    example: api.Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    elements = example.dir / "model" / "elements.toml"
    load = writes.load_project

    def meanwhile(*args: Any, **kwargs: Any) -> Any:
        elements.write_text(elements.read_text("utf-8") + "\n", "utf-8")  # someone edits
        return load(*args, **kwargs)

    monkeypatch.setattr(writes, "load_project", meanwhile)
    edited = elements.read_text("utf-8") + "\n"
    with pytest.raises(api.StaleWrite) as stale:
        create(example, "element", {"name": "late"})
    assert stale.value.files == ("model/elements.toml",)
    assert elements.read_text("utf-8") == edited


def test_store_changes_and_write(example: api.Session) -> None:
    store = ModelStore(example.dir)
    loaded = store.load()
    assert store.changes(loaded.model) == {}
    renamed = loaded.model.elements["E-5F97P994"]
    import dataclasses

    model = dataclasses.replace(
        loaded.model,
        elements={**loaded.model.elements, renamed.id: dataclasses.replace(renamed, name="dec")},
    )
    changes = store.changes(model)
    assert set(changes) == {
        Path("model/elements.toml"),
        Path("requirements/R-38JSYHRG-nulls-not-coerced.md"),
    }
    # A load with the changes as overrides sees them without writing anything.
    assert store.load(changes).model.elements[renamed.id].name == "dec"
    assert store.load().model.elements[renamed.id].name == "decoder"
    (example.dir / "model" / "elements.toml").write_text("# edited\n", "utf-8")
    with pytest.raises(StaleFiles):
        store.write(changes, expected=loaded.files)


# ---- use_template (api.md §4.10)


@pytest.fixture
def testkit(tmp_path: Path) -> api.Session:
    packs = tmp_path / "packs"
    shutil.copytree(REPO / "tests" / "packs" / "testkit", packs / "testkit")
    api.init(tmp_path / "repo")
    config = tmp_path / "repo" / "pernocta" / "pernocta.toml"
    config.write_text(
        config.read_text("utf-8").replace("[packs]\n", '[packs]\ntestkit = "*"\n'), "utf-8"
    )
    session = api.open_project(tmp_path / "repo", packs)
    locked(session)
    return session


# What a copy guarantees: the mapping and conformance (ADR 0017 §2–§6). Flows (G9) and
# invariants (G10) are graded on the instance's own, open intervals, and may be warnings.
TEMPLATE_CODES = {"M1", "M2", "M3", "G5", "G6", "G7", "G8"}


def _no_errors(result: api.WriteResult) -> None:
    assert not TEMPLATE_CODES & {f.code for f in result.findings_added}
    assert all(str(f.severity) != "error" for f in result.findings_added)


def test_an_instance_copied_from_its_template_conforms(testkit: api.Session) -> None:
    system = create(testkit, "element", {"name": "lookup"}).created[0]
    result = use_template(testkit, "testkit:call", parent="lookup", actor=PERSON)
    types = [r.record_type for r in result.created]
    assert types == ["instance"] + ["element"] * 2 + ["port"] * 4 + ["connection"] * 2 + [
        "invariant"
    ]
    _no_errors(result)
    instance, caller = result.created[0], result.created[1]
    assert caller.path == "lookup.caller"
    model = ModelStore(testkit.dir).load().model
    assert model.instances[instance.id].template == "testkit:call"
    assert model.elements[caller.id].parent == system.id
    entries = {e for r in result.created[1:] for e in _record(model, r).templates}
    assert {e.instance for e in entries} == {instance.id}
    # The callee's result names the callee's own input: mapped to the image of that input.
    callee_result = next(
        p for p in model.ports.values() if p.name == "result" and p.element == result.created[2].id
    )
    inputs = {i for ports in callee_result.affected_by.values() for i in ports}
    assert inputs <= set(model.ports) | {"unmodelled"}
    (invariant,) = model.invariants.values()
    assert invariant.from_refs | invariant.to_refs <= set(model.ports) | set(model.elements)


def test_an_instance_around_existing_elements(testkit: api.Session) -> None:
    a = create(testkit, "element", {"name": "a", "kinds": {"exact": ["testkit.component"]}})
    a_id = a.created[0].id
    result = use_template(testkit, "testkit:call", assign={"caller": "a"}, actor=PERSON)
    assert [r.id for r in result.updated] == [a_id]
    instance = result.created[0]
    assert result.created[1].path == "callee"
    record = testkit.get(a_id, depth=0).record
    assert "parent" not in record  # an assigned element stays where it is
    assert record["templates"] == [{"of": "testkit:E-TKC00001", "instance": instance.id}]
    _no_errors(result)

    # An assigned port must be where the template's is.
    out = create(testkit, "port", {"element": a_id, "name": "other", "direction": "consumes"})
    with pytest.raises(api.UsageError, match="can't image"):
        use_template(
            testkit, "testkit:call", assign={"caller": a_id, "caller:call": out.created[0].id}
        )


def test_copies_and_refusals(testkit: api.Session) -> None:
    copied = use_template(testkit, "testkit:feed", copy=True)
    assert copied.created[0].record_type == "element"  # no instance record
    model = ModelStore(testkit.dir).load().model
    assert all(not _record(model, r).templates for r in copied.created)
    assert model.instances == {}
    with pytest.raises(api.UnknownReference, match="testkit's templates: call, feed, import"):
        use_template(testkit, "testkit:nothing")
    with pytest.raises(api.UnknownReference):
        use_template(testkit, "E-TKC00001")
    with pytest.raises(api.UnknownReference):
        use_template(testkit, "testkit:call", assign={"nobody": "source"})


def _record(model: Any, ref: api.Ref) -> Any:
    return getattr(model, f"{ref.record_type}s")[ref.id]
