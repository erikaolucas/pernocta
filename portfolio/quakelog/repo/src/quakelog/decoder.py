"""Decoder: narrows raw GeoJSON features into validated `Event` records.

This is the boundary where the external, partly known payload (see the fixtures and
PLAN.md §3) becomes an exact type. Anything that doesn't fit is rejected and counted, never
coerced (requirement 6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

# Observed so far: "automatic", "reviewed", and "deleted" with includedeleted=true.
Status = Literal["automatic", "reviewed", "deleted"]

# Documented alert levels, plus null when no alert was issued.
Alert = Literal["green", "yellow", "orange", "red"]


class Event(BaseModel):
    """One earthquake (or explosion, quarry blast, …) as stored locally."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    time_ms: int
    updated_ms: int
    longitude: float
    latitude: float
    depth_km: float  # can be negative (above the reference surface)
    mag: float | None  # observed as JSON int or float; null allowed until the docs are checked
    mag_type: str | None
    place: str | None  # empty for deleted events
    event_type: str  # open set: earthquake, explosion, quarry blast, …
    status: Status
    felt: int | None
    cdi: float | None
    mmi: float | None
    alert: Alert | None
    tsunami: bool
    net: str
    url: str


@dataclass(frozen=True)
class Rejected:
    """A feature that couldn't be decoded, with the reason."""

    feature_id: str | None
    reason: str


def decode_feature(feature: dict[str, Any]) -> Event:
    """Decode one GeoJSON feature. Raises ValueError (pydantic's ValidationError) on mismatch."""
    raise NotImplementedError("M1: requirements 1, 6, 7")


def decode_collection(document: dict[str, Any]) -> tuple[list[Event], list[Rejected]]:
    """Decode every feature in a FeatureCollection, keeping going past bad features."""
    raise NotImplementedError("M1: requirements 1, 6, 7")
