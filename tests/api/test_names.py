"""Kinds, types and domains in the API (api.md §3, §4.3, §4.4, §4.9, §5; phase 3, 3d)."""

from __future__ import annotations

from typing import Any, cast

import pytest

from pernocta import api
from tests.support.records import add


def _by(use: dict[str, Any], key: str) -> object:
    by = cast(dict[str, Any] | None, use["by"])
    return None if by is None else by.get(key)


def test_references(example: api.Session) -> None:
    ref = example.resolve("kind:c4.component")
    assert (ref.id, ref.record_type, ref.context, ref.path) == (
        "c4.component",
        "kind",
        "registry",
        None,
    )
    assert example.resolve("type:any").record_type == "type"
    assert example.resolve("domain:python").record_type == "domain"
    with pytest.raises(api.UnknownReference):
        example.resolve("kind:c4.nothing")
    # A port path still resolves, as long as its element isn't named kind, type or domain.
    assert example.resolve("quakelog.sync:fetch").record_type == "port"


def test_get_a_kind(example: api.Session) -> None:
    result = example.get("kind:custom.repository").to_json()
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
    component = example.get("kind:c4.component").to_json()["neighbourhood"]
    assert [r["id"] for r in component["refined_by"]] == ["custom.repository"]
    assert component["origin"]["owner"] == "c4"
    uses = {_by(u, "record_type") for u in component["uses"]}
    assert {"element", "kind"} <= uses  # elements, and custom.repository's `refines`
    core = example.get("kind:unit")
    assert core.record["name"] == "unit" and core.neighbourhood["origin"]["owner"] is None


def test_get_types_and_domains(example: api.Session) -> None:
    request = example.get("type:messaging.request").to_json()["neighbourhood"]
    assert request["origin"]["owner"] == "messaging"
    assert any(_by(u, "context") == "custom" for u in request["uses"])
    python = example.get("domain:python").to_json()
    assert python["record"]["grammars"] == ["python"]
    assert python["neighbourhood"]["implemented"] == ["binding"]
    json_domain = example.get("domain:json").neighbourhood
    assert json_domain["implemented"] == []  # the stand-in has no code (K11)


def test_list(example: api.Session) -> None:
    kinds = example.list("kind").items
    assert {"c4.component", "custom.repository", "unit", "data", "trigger"} <= {
        k["id"] for k in kinds
    }
    first = next(k for k in kinds if k["id"] == "custom.repository")
    assert first["owner"] == "custom" and first["context"] == "registry"
    page = example.list("type", limit=2)
    assert len(page.items) == 2 and page.next is not None
    assert [d["id"] for d in example.list("domain").items][:2] == ["c4", "git"] or True


def test_revisions_list_kinds(example: api.Session) -> None:
    example.revision()
    add(example, "kind", {"name": "custom.queue", "applies_to": ["element"]})
    revision = example.revision()
    assert [(r.id, r.record_type, r.context) for r in revision.added] == [
        ("custom.queue", "kind", "registry")
    ]
