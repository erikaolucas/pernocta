"""The TOML snippets in structure-format.md are real records: each loads as a project."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from conftest import REPO

from pernocta import api
from pernocta.operations.format.work import format as format_project
from pernocta.store import ModelStore
from pernocta.store.files import HEADER

SPEC = REPO / "docs" / "spec" / "structure-format.md"
SNIPPETS = re.findall(r"```toml\n(.*?)```", SPEC.read_text(encoding="utf-8"), flags=re.DOTALL)
FILE_COMMENT = re.compile(r"^# ((?:model|templates/\w+)/\w+\.toml)\n", flags=re.MULTILINE)


def _files(snippet: str) -> dict[str, str]:
    """`# model/<file>` and `# templates/<name>/<file>` comments split a snippet into the files
    its records belong in."""
    parts = FILE_COMMENT.split(snippet)
    assert parts[0] == "", "a snippet starts with a `# model/<file>` or `# templates/` comment"
    pairs = zip(parts[1::2], parts[2::2], strict=True)
    return {name: body.rstrip("\n") + "\n" for name, body in pairs}


def test_there_are_snippets() -> None:
    assert len(SNIPPETS) == 4


def _requirement_stubs(snippet: str, project: Path) -> None:
    """A requirement file for each requirement a snippet names, with the sections it names."""
    sections: dict[str, set[str]] = {}
    for key, section in re.findall(r"(R-[0-9A-HJKMNP-TV-Z]{8})(?:#([a-z0-9-]+))?", snippet):
        sections.setdefault(key, set()).update({section} if section else set())
    for key, slugs in sections.items():
        body = "".join(f"\n## {slug.replace('-', ' ').capitalize()}\n" for slug in sorted(slugs))
        (project / "requirements").mkdir(exist_ok=True)
        (project / "requirements" / f"{key}-stub.md").write_text(
            f"---\nid: {key}\ntitle: Stub\nkind: functional\n---\n{body}", encoding="utf-8"
        )


@pytest.mark.parametrize("snippet", SNIPPETS, ids=lambda s: s.split("\n")[2])
def test_snippet_loads_in_canonical_form(snippet: str, empty_project: Path) -> None:
    for name, body in _files(snippet).items():
        path = empty_project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER + "\n" + body, encoding="utf-8")
    _requirement_stubs(snippet, empty_project)
    format_project(api.open_project(empty_project))  # writes the stubs' generated blocks
    assert ModelStore(empty_project).load().findings == ()
