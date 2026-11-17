"""A new requirement (api.md §4.8, record-format §7): a file with front matter and an empty
body, under `pernocta/requirements/`, for a person to write."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pernocta.api.errors import AlreadyExists, ProjectLoadError, UnknownReference, UsageError
from pernocta.api.reading import ID
from pernocta.api.results import Json, Result
from pernocta.model.ids import new_id, normalize_id
from pernocta.requirements import DIRECTORY as REQUIREMENTS_DIR
from pernocta.requirements import KINDS as REQUIREMENT_KINDS
from pernocta.requirements import file_slug, new_file_text
from pernocta.store import LoadError, ModelStore

if TYPE_CHECKING:
    from pernocta.api.session import Actor, Session


@dataclass(frozen=True)
class NewRequirementResult(Result):
    id: str
    file: str  # relative to the pernocta/ directory

    def body(self) -> Json:
        return {"id": self.id, "file": self.file}

    def summary(self) -> str:
        return f"created requirement {self.id}: {self.file}"


def new_requirement(
    session: Session, title: str, kind: str, parent: str | None = None, actor: Actor | None = None
) -> NewRequirementResult:
    """A new requirement file, with front matter and an empty body (record-format §7)."""
    del actor  # for the change journal (api.md §7)
    if not title.strip() or "\n" in title:
        raise UsageError("a requirement's title is one line of text")
    if kind not in REQUIREMENT_KINDS:
        raise UsageError(f"a requirement's kind is one of {', '.join(REQUIREMENT_KINDS)}")
    store = ModelStore(session.dir)
    try:
        loaded = store.load()
    except LoadError as error:
        raise ProjectLoadError(error.problems) from error
    parent_id = None
    if parent is not None:
        parent_id = normalize_id(parent) if ID.fullmatch(parent.strip()) else parent
        if parent_id not in loaded.requirements:
            raise UnknownReference(parent, f"no requirement {parent_id}")
    key = new_id("R", loaded.requirements.keys())
    file = REQUIREMENTS_DIR / f"{key}-{file_slug(title)}.md"
    if (session.dir / file).exists():
        raise AlreadyExists(session.dir / file)
    store.write_texts({file: new_file_text(key, title.strip(), kind, parent_id)})
    return NewRequirementResult(key, file.as_posix())
