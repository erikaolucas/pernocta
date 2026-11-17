"""Reading the MCP server's resources (api.md §5): the resource registered for a URI, read
as its own media type or another form of it. What each URI names is registered by the
operation slice it belongs to (ADR 0034 §3): records, kinds, icons and requirements by
`show`, the findings by `check`. The server presents every registered resource and names
none.

Pure: nothing here knows the SDK, so resources are tested by reading them on a session.
"""

from __future__ import annotations

from collections.abc import Iterable

from pernocta.api import operations as registration
from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import ResourceResult
from pernocta.api.session import Session

RESOURCES = registration.resources()


def read(
    session: Session,
    uri: str,
    media_type: str | None = None,
    resources: Iterable[registration.Resource] = RESOURCES,
) -> ResourceResult:
    """A resource (api.md §5). `media_type` asks for another form of it, if it has one:
    `text/html` renders a requirement (ADR 0024 §7)."""
    for resource in resources:
        values = resource.values(uri)
        if values is None:
            continue
        if media_type is None or media_type == resource.media_type:
            return ResourceResult(uri, resource.media_type, resource.read(session, uri, values))
        form = resource.forms.get(media_type)
        if form is None:
            raise UsageError(f"{uri} is read as {resource.media_type}, not {media_type}")
        return ResourceResult(uri, media_type, form(session, uri, values))
    raise UnknownReference(uri, "no pernocta resource has that URI")
