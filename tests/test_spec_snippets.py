"""The TOML snippets in structure-format.md are real records: each loads as a project."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from conftest import REPO

from pernocta.store import ModelStore
from pernocta.store.files import HEADER

SPEC = REPO / "docs" / "spec" / "structure-format.md"
SNIPPETS = re.findall(r"```toml\n(.*?)```", SPEC.read_text(encoding="utf-8"), flags=re.DOTALL)
FILE_COMMENT = re.compile(r"^# ((?:model|templates)/\w+\.toml)\n", flags=re.MULTILINE)


def _files(snippet: str) -> dict[str, str]:
    """`# model/<file>` and `# templates/<file>` comments split a snippet into the files its
    records belong in."""
    parts = FILE_COMMENT.split(snippet)
    assert parts[0] == "", "a snippet starts with a `# model/<file>` or `# templates/` comment"
    pairs = zip(parts[1::2], parts[2::2], strict=True)
    return {name: body.rstrip("\n") + "\n" for name, body in pairs}


def test_there_are_snippets() -> None:
    assert len(SNIPPETS) == 4


@pytest.mark.parametrize("snippet", SNIPPETS, ids=lambda s: s.split("\n")[2])
def test_snippet_loads_in_canonical_form(snippet: str, empty_project: Path) -> None:
    for name, body in _files(snippet).items():
        path = empty_project / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(HEADER + "\n" + body, encoding="utf-8")
    assert ModelStore(empty_project).load().findings == ()
