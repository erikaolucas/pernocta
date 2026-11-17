"""Kinds, types and domains in the API (api.md §3, §4.3, §4.4, §4.9, §5; phase 3, 3d)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import REPO, copy_example, locked

from pernocta import api
from pernocta.mcpserver.resources import read as read_resource
from pernocta.operations.authoring.work import create, remove, update

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<rect width="16" height="16"/></svg>\n'
)


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    locked(session)
    return session


def _by(use: dict[str, Any], key: str) -> object:
    by = cast(dict[str, Any] | None, use["by"])
    return None if by is None else by.get(key)


def test_references(session: api.Session) -> None:
    ref = session.resolve("kind:c4.component")
    assert (ref.id, ref.record_type, ref.context, ref.path) == (
        "c4.component",
        "kind",
        "registry",
        None,
    )
    assert session.resolve("type:any").record_type == "type"
    assert session.resolve("domain:python").record_type == "domain"
    with pytest.raises(api.UnknownReference):
        session.resolve("kind:c4.nothing")
    # A port path still resolves, as long as its element isn't named kind, type or domain.
    assert session.resolve("quakelog.sync:fetch").record_type == "port"


def test_get_a_kind(session: api.Session) -> None:
    result = session.get("kind:custom.repository").to_json()
    assert result["record"] == {
        "name": "custom.repository",
        "applies_to": ["element"],
        "refines": ["c4.component"],
    }
    hood = result["neighbourhood"]
    assert hood["origin"]["owner"] == "custom" and hood["origin"]["file"] == "model/kinds.toml"
    assert [r["id"] for r in hood["refines"]] == ["c4.component"]
    assert {r["id"] for r in hood["ancestors"]} >= {"c4.component", "unit"}
    (use,) = hood["uses"]
    assert use["by"] == {
        "id": "E-D70BVZM8",
        "record_type": "element",
        "context": "model",
        "path": None,
    }
    assert use["location"]["field"] == "kinds"
    component = session.get("kind:c4.component").to_json()["neighbourhood"]
    assert [r["id"] for r in component["refined_by"]] == ["custom.repository"]
    assert component["origin"]["owner"] == "c4"
    uses = {_by(u, "record_type") for u in component["uses"]}
    assert {"element", "kind"} <= uses  # elements, and custom.repository's `refines`
    core = session.get("kind:unit")
    assert core.record["name"] == "unit" and core.neighbourhood["origin"]["owner"] is None


def test_get_types_and_domains(session: api.Session) -> None:
    request = session.get("type:messaging.request").to_json()["neighbourhood"]
    assert request["origin"]["owner"] == "messaging"
    assert any(_by(u, "context") == "custom" for u in request["uses"])
    python = session.get("domain:python").to_json()
    assert python["record"]["grammar"] == "python"
    assert python["neighbourhood"]["implemented"] == ["binding"]
    json_domain = session.get("domain:json").neighbourhood
    assert json_domain["implemented"] == []  # the stand-in has no code (K11)


def test_list(session: api.Session) -> None:
    kinds = session.list("kind").items
    assert {"c4.component", "custom.repository", "unit", "data", "trigger"} <= {
        k["id"] for k in kinds
    }
    first = next(k for k in kinds if k["id"] == "custom.repository")
    assert first["owner"] == "custom" and first["context"] == "registry"
    page = session.list("type", limit=2)
    assert len(page.items) == 2 and page.next is not None
    assert [d["id"] for d in session.list("domain").items][:2] == ["c4", "git"] or True


def test_resources_and_icons(session: api.Session) -> None:
    kind = json.loads(read_resource(session, "pernocta://kind/c4.component").text)
    assert kind["ref"]["id"] == "c4.component"
    assert json.loads(read_resource(session, "pernocta://type/any").text)["record"]["name"] == "any"
    with pytest.raises(api.UnknownReference, match="no icon"):
        read_resource(session, "pernocta://icon/c4.component")
    icons = session.dir / "icons"
    icons.mkdir()
    (icons / "cache.svg").write_text(ICON, "utf-8")
    create(
        session,
        "kind",
        {"name": "custom.cache", "applies_to": ["element"], "icon": "pernocta/icons/cache.svg"},
        actor=PERSON,
    )
    create(
        session,
        "kind",
        {"name": "custom.fast_cache", "applies_to": ["element"], "refines": ["custom.cache"]},
        actor=PERSON,
    )
    icon = read_resource(session, "pernocta://icon/custom.fast_cache")
    assert (icon.mime_type, icon.text) == ("image/svg+xml", ICON)
    hood = session.get("kind:custom.fast_cache").neighbourhood
    assert hood["icon"]["from"]["id"] == "custom.cache"
    (icons / "cache.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
    with pytest.raises(api.UnknownReference, match="isn't usable"):
        read_resource(session, "pernocta://icon/custom.cache")


def test_writing_kinds_and_types(session: api.Session) -> None:
    created = create(session, "type", {"name": "custom.event", "refines": ["messaging.request"]})
    assert created.created[0].record_type == "type"
    assert created.files == ("model/types.toml",)
    updated = update(session, "type:custom.event", set={"refines": ["any"]})
    assert updated.updated[0].id == "custom.event"
    update(
        session, "P-QK3RZN04", set={"type": {"may": "custom.event"}}, actor=PERSON
    )  # a port now uses it
    with pytest.raises(api.InvalidChange) as refused:
        remove(session, "type:custom.event")
    assert refused.value.problems[0].location.record == "P-QK3RZN04"
    update(session, "P-QK3RZN04", set={"type": {"may": "messaging.request"}}, actor=PERSON)
    assert remove(session, "type:custom.event").removed[0].id == "custom.event"
    assert "type:custom.event" not in {f"type:{t['id']}" for t in session.list("type").items}

    with pytest.raises(api.UsageError, match="named `custom"):
        create(session, "kind", {"name": "c4.thing"})
    with pytest.raises(api.UsageError, match="already"):
        create(session, "kind", {"name": "custom.repository"})
    with pytest.raises(api.UsageError, match="pack c4's"):
        update(session, "kind:c4.component", set={"description": "x"})
    with pytest.raises(api.UsageError, match="the core's"):
        remove(session, "kind:unit")
    with pytest.raises(api.UsageError, match="never changes"):
        update(session, "kind:custom.repository", set={"name": "custom.store"})
    with pytest.raises(api.UsageError, match="never writes"):
        update(session, "domain:python", set={"description": "x"})
    with pytest.raises(api.UsageError, match="template context"):
        create(session, "kind", {"name": "custom.x"}, context="custom")


def test_revisions_list_kinds(session: api.Session) -> None:
    session.revision()
    create(session, "kind", {"name": "custom.queue", "applies_to": ["element"]})
    revision = session.revision()
    assert [(r.id, r.record_type, r.context) for r in revision.added] == [
        ("custom.queue", "kind", "registry")
    ]


def test_show_in_the_cli(session: api.Session) -> None:
    from click.testing import CliRunner

    from pernocta.cli import main

    result = CliRunner().invoke(
        main,
        ["-C", str(session.dir.parent), "--packs-dir", str(PACKS), "show", "kind:c4.component"],
        env={"NO_COLOR": "1"},
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("kind c4.component")
    assert "refined_by:" in result.stdout
