"""Fetcher: talks to the USGS FDSN Event Web Service.

Responsible only for HTTP: building queries, splitting windows so that no query exceeds
the service limit, and classifying responses. It returns raw GeoJSON documents; turning
them into events is the decoder's job.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

BASE_URL = "https://earthquake.usgs.gov/fdsnws/event/1"

# The service rejects `limit` above this with a 400, and `count` reports it as `maxAllowed`.
MAX_EVENTS_PER_QUERY = 20_000

USER_AGENT = "quakelog/0.1 (+https://github.com/; pernocta portfolio project)"


@dataclass(frozen=True)
class Window:
    """A half-open time window [start, end)."""

    start: datetime
    end: datetime


@dataclass(frozen=True)
class Filters:
    min_magnitude: float | None = None
    include_deleted: bool = False


class FetchError(Exception):
    """Base class for every way a fetch can fail."""


class BadRequest(FetchError):
    """HTTP 400: the service rejected a parameter. The body is a text/plain explanation."""


class ServiceUnavailable(FetchError):
    """HTTP 5xx, including gateway timeouts that come back as HTML, not the API's own format."""


class UnexpectedResponse(FetchError):
    """A status or content type outside the known response set."""


class UsgsClient:
    """Sequential, polite client for the USGS event service (requirement 9)."""

    def __init__(self, base_url: str = BASE_URL, timeout_s: float = 60.0) -> None:
        self.base_url = base_url
        self.timeout_s = timeout_s

    def count(self, window: Window, filters: Filters) -> int:
        """Number of events matching the window and filters (`/count?format=geojson`)."""
        raise NotImplementedError("M1: requirement 1")

    def query(self, window: Window, filters: Filters) -> dict[str, Any]:
        """One `/query?format=geojson` request. Returns the decoded JSON document.

        Raises BadRequest, ServiceUnavailable or UnexpectedResponse for anything other than
        a 200 JSON response. An empty window is a 200 with zero features, not an error.
        """
        raise NotImplementedError("M1: requirement 1")


def split_window(window: Window, count: int, limit: int = MAX_EVENTS_PER_QUERY) -> list[Window]:
    """Split a window into sub-windows expected to stay under `limit` events (requirement 3).

    Pure function: callers re-count each half and split again if needed.
    """
    raise NotImplementedError("M2: requirement 3")
