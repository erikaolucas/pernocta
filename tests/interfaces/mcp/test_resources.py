"""The MCP server's resources (api.md §8): records, findings, requirements as Markdown
or HTML, kinds, types and icons, read through the core."""

from __future__ import annotations

import json

import pytest

from pernocta import api
from pernocta.mcpserver.resources import read as read_resource
from pernocta.requirements import new_file_text
from tests.support.records import add


def test_resources(example: api.Session) -> None:
    element = read_resource(example, "pernocta://element/E-4V92381F")
    assert element.mime_type == "application/json"
    assert json.loads(element.text)["ref"]["path"] == "quakelog.sync"
    instance = json.loads(read_resource(example, "pernocta://instance/T-5WQX2E9N").text)
    assert instance["record"]["template"] == "custom:usgs_fdsn_event"
    template = read_resource(example, "pernocta://template/custom/E-6Q2CA7KX")
    assert json.loads(template.text)["ref"]["context"] == "custom"
    findings = json.loads(read_resource(example, "pernocta://findings").text)
    assert findings["api"] == 0 and "counts" in findings
    requirement = read_resource(example, "pernocta://requirement/R-EY9YGQ5V")
    assert requirement.mime_type == "text/markdown"
    with pytest.raises(api.UnknownReference):
        read_resource(example, "pernocta://requirement/R-0000000Z")
    with pytest.raises(api.UnknownReference):
        read_resource(example, "https://example.com")


ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<rect width="16" height="16"/></svg>\n'
)


def test_resources_and_icons(example: api.Session) -> None:
    kind = json.loads(read_resource(example, "pernocta://kind/c4.component").text)
    assert kind["ref"]["id"] == "c4.component"
    assert json.loads(read_resource(example, "pernocta://type/any").text)["record"]["name"] == "any"
    with pytest.raises(api.UnknownReference, match="no icon"):
        read_resource(example, "pernocta://icon/c4.component")
    icons = example.dir / "icons"
    icons.mkdir()
    (icons / "cache.svg").write_text(ICON, "utf-8")
    add(
        example,
        "kind",
        {"name": "custom.cache", "applies_to": ["element"], "icon": "pernocta/icons/cache.svg"},
    )
    add(
        example,
        "kind",
        {"name": "custom.fast_cache", "applies_to": ["element"], "refines": ["custom.cache"]},
    )
    icon = read_resource(example, "pernocta://icon/custom.fast_cache")
    assert (icon.mime_type, icon.text) == ("image/svg+xml", ICON)
    hood = example.get("kind:custom.fast_cache").neighbourhood
    assert hood["icon"]["from"]["id"] == "custom.cache"
    (icons / "cache.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
    with pytest.raises(api.UnknownReference, match="isn't usable"):
        read_resource(example, "pernocta://icon/custom.cache")


def test_requirements_as_html(example: api.Session) -> None:
    path = example.dir / "requirements" / "R-AAAAAAAA-rendered-safely.md"
    path.write_text(
        new_file_text("R-AAAAAAAA", "Rendered safely", "functional", None)
        + "\n## Why it matters\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1)) "
        "[good](https://example.com)\n\n## Why it matters\n",
        encoding="utf-8",
    )
    uri = "pernocta://requirement/R-AAAAAAAA"
    html = read_resource(example, uri, "text/html")
    assert html.mime_type == "text/html"
    assert '<h2 id="why-it-matters">' in html.text and '<h2 id="why-it-matters-1">' in html.text
    assert "<script>" not in html.text and "&lt;script&gt;" in html.text
    assert 'href="javascript' not in html.text  # left as text, not a link
    assert '<a href="https://example.com">good</a>' in html.text
    assert "title:" not in html.text  # no front matter
    assert read_resource(example, uri, "text/markdown").text == path.read_text(encoding="utf-8")
    with pytest.raises(api.UsageError):
        read_resource(example, "pernocta://findings", "text/html")
