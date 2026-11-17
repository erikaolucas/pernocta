"""Requirements in the core API (api.md §4.3, §4.4): `get` and `list` on requirement files."""

from __future__ import annotations

import pytest

from pernocta import api
from pernocta.mcpserver.resources import read as read_resource


def test_get_a_requirement(example: api.Session) -> None:
    result = example.get("r-3fc8jvsw")
    assert result.ref.record_type == "requirement"
    assert result.record["file"] == "requirements/R-3FC8JVSW-deleted-events.md"
    hood = result.neighbourhood
    (satisfier,) = hood["satisfied_by"]
    assert (satisfier["ref"]["id"], satisfier["section"]) == ("E-D70BVZM8", "options")
    assert satisfier["ref"]["path"] is not None
    assert "options" in [h["slug"] for h in hood["headings"]]
    assert example.get("R-3FC8JVSW", depth=0).neighbourhood == {}
    with pytest.raises(api.UnknownReference):
        example.get("R-0000000Z")


def test_list_and_read_requirements(example: api.Session) -> None:
    page = example.list("requirement", limit=3)
    assert [i["id"] for i in page.items] == ["R-38JSYHRG", "R-3FC8JVSW", "R-EY9YGQ5V"]
    assert page.next == "R-SXTTFEN4"
    assert example.list("requirement", cursor=page.next).next is None
    resource = read_resource(example, "pernocta://requirement/R-EY9YGQ5V")
    assert resource.mime_type == "text/markdown"
    path = example.dir / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    assert resource.text == path.read_text(encoding="utf-8")
