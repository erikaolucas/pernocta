"""Writing kinds and types (api.md §4.9, §4.14): the project's own, by name."""

from __future__ import annotations

import pytest

from pernocta import api
from pernocta.operations.authoring.work import create, remove, update
from tests.support import PERSON


def test_writing_kinds_and_types(example: api.Session) -> None:
    created = create(example, "type", {"name": "custom.event", "refines": ["messaging.request"]})
    assert created.created[0].record_type == "type"
    assert created.files == ("model/types.toml",)
    updated = update(example, "type:custom.event", set={"refines": ["any"]})
    assert updated.updated[0].id == "custom.event"
    update(
        example, "P-QK3RZN04", set={"type": {"may": "custom.event"}}, actor=PERSON
    )  # a port now uses it
    with pytest.raises(api.InvalidChange) as refused:
        remove(example, "type:custom.event")
    assert refused.value.problems[0].location.record == "P-QK3RZN04"
    update(example, "P-QK3RZN04", set={"type": {"may": "messaging.request"}}, actor=PERSON)
    assert remove(example, "type:custom.event").removed[0].id == "custom.event"
    assert "type:custom.event" not in {f"type:{t['id']}" for t in example.list("type").items}

    with pytest.raises(api.UsageError, match="named `custom"):
        create(example, "kind", {"name": "c4.thing"})
    with pytest.raises(api.UsageError, match="already"):
        create(example, "kind", {"name": "custom.repository"})
    with pytest.raises(api.UsageError, match="pack c4's"):
        update(example, "kind:c4.component", set={"description": "x"})
    with pytest.raises(api.UsageError, match="the core's"):
        remove(example, "kind:unit")
    with pytest.raises(api.UsageError, match="never changes"):
        update(example, "kind:custom.repository", set={"name": "custom.store"})
    with pytest.raises(api.UsageError, match="never writes"):
        update(example, "domain:python", set={"description": "x"})
    with pytest.raises(api.UsageError, match="template context"):
        create(example, "kind", {"name": "custom.x"}, context="custom")
