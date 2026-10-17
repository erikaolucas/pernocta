"""The recorded USGS responses still show the variability PLAN.md §3 relies on.

These tests guard the fixtures themselves: if a fixture is regenerated and loses a variant
(a null field, an unusual event type, a deleted event), the decoder tests would silently
stop covering it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def properties(name: str) -> list[dict[str, Any]]:
    return [feature["properties"] for feature in load(name)["features"]]


def test_events_cover_the_observed_variants() -> None:
    props = properties("query_events.json")
    assert any(isinstance(p["mag"], int) for p in props), "integral magnitude as JSON int"
    assert any(p["alert"] is None for p in props) and any(p["alert"] for p in props)
    assert any(p["felt"] is None for p in props) and any(p["felt"] is not None for p in props)
    assert {"earthquake", "explosion", "quarry blast"} <= {p["type"] for p in props}
    assert all(p["tz"] is None for p in props)


def test_negative_depth_present() -> None:
    depths = [f["geometry"]["coordinates"][2] for f in load("query_events.json")["features"]]
    assert min(depths) < 0


def test_deleted_events_present_when_requested() -> None:
    statuses = {p["status"] for p in properties("query_includedeleted.json")}
    assert "deleted" in statuses


def test_empty_window_is_a_normal_collection() -> None:
    document = load("query_empty.json")
    assert document["type"] == "FeatureCollection"
    assert document["features"] == []


def test_error_bodies_are_not_json() -> None:
    assert (FIXTURES / "error_400_bad_param.txt").read_text().startswith("Error 400")
    assert "<html>" in (FIXTURES / "gateway_504.html").read_text()


def test_count_reports_the_query_limit() -> None:
    assert load("count.json")["maxAllowed"] == 20_000
