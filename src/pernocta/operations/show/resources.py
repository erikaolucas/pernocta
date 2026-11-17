"""What `show`'s resources read (api.md §5): a record as `get` gives it, an icon, and a
requirement file as Markdown or HTML."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from pernocta.api import names, reading
from pernocta.api.operations import Listed
from pernocta.api.uris import uri
from pernocta.requirements import render_html

if TYPE_CHECKING:
    from pernocta.api.session import Session


def record(session: Session, ref: str) -> str:
    """What `get` gives for `ref`, as JSON."""
    return json.dumps(session.get(ref).to_json(), ensure_ascii=False)


def icon(session: Session, uri: str, kind: str) -> str:
    return names.icon(session.load(), uri, kind).text


def requirement(session: Session, key: str) -> str:
    project = session.load()
    return project.project.requirements[reading.resolve(project, key).id].text


def requirement_html(session: Session, key: str) -> str:
    """A requirement rendered for people (ADR 0024 §7)."""
    project = session.load()
    return render_html(project.project.requirements[reading.resolve(project, key).id])


def requirements(session: Session) -> list[Listed]:
    items = session.list("requirement", "model", None, 10_000).items
    return [Listed(uri("requirement", i["id"]), i["id"], i.get("title")) for i in items]


def views(session: Session) -> list[Listed]:
    items = session.list("view", "model", None, 10_000).items
    return [Listed(uri("view", i["id"]), i.get("name", i["id"])) for i in items]
