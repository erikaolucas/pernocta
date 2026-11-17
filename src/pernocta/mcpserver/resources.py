"""The MCP server's resources (api.md §5): records, requirements, findings, registry names
and icons by URI. Each is a read of the core API (`pernocta.api.reading`), so a resource
says what `get` says, and the findings what `check` says unscoped.

Pure: nothing here knows the SDK, so resources are tested by reading them on a session.
"""

from __future__ import annotations

import json
import re

from pernocta.api import names, reading
from pernocta.api.errors import UnknownReference, UsageError
from pernocta.api.results import CheckResult, ResourceResult
from pernocta.api.session import Session
from pernocta.requirements import render_html


def read(session: Session, uri: str, media_type: str | None = None) -> ResourceResult:
    """A resource (api.md §5). `media_type` asks for another form: `text/html` renders a
    requirement (ADR 0024 §7)."""
    if media_type is not None:
        wanted = re.fullmatch(r"pernocta://requirement/(\S+)", uri)
        if media_type == "text/html" and wanted:
            project = session.load()
            key = reading.resolve(project, wanted.group(1)).id
            html = render_html(project.project.requirements[key])
            return ResourceResult(uri, "text/html", html)
        found = read(session, uri)
        if media_type != found.mime_type:
            raise UsageError(f"{uri} is read as {found.mime_type}, not {media_type}")
        return found
    if uri == "pernocta://findings":
        findings = CheckResult(session.load().findings)
        text = json.dumps(findings.to_json(), ensure_ascii=False)
        return ResourceResult(uri, "application/json", text)
    match = re.fullmatch(r"pernocta://(element|port|connection|invariant|instance|view)/(\S+)", uri)
    template = re.fullmatch(r"pernocta://template/([a-z0-9_]+)/(\S+)", uri)
    if match:
        ref = match.group(2)
    elif template:
        ref = f"{template.group(1)}:{template.group(2)}"
    elif named := re.fullmatch(r"pernocta://(kind|type|domain)/(\S+)", uri):
        ref = f"{named.group(1)}:{named.group(2)}"
    elif icon := re.fullmatch(r"pernocta://icon/(\S+)", uri):
        return names.icon(session.load(), uri, icon.group(1))
    elif requirement := re.fullmatch(r"pernocta://requirement/(\S+)", uri):
        project = session.load()
        key = reading.resolve(project, requirement.group(1)).id
        text = project.project.requirements[key].text
        return ResourceResult(uri, "text/markdown", text)
    else:
        raise UnknownReference(uri, "no pernocta resource has that URI")
    text = json.dumps(session.get(ref).to_json(), ensure_ascii=False)
    return ResourceResult(uri, "application/json", text)
