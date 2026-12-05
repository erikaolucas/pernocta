"""Every finding code the core can report is documented in record-format §6 and listed in the
glossary, and no other."""

from __future__ import annotations

import ast
import re

from tests.support import REPO

CODE = re.compile(r"(S|D|K|G|M|RL|RQ)[0-9]+")


def _emitted() -> set[str]:
    found: set[str] = set()
    for path in (REPO / "src" / "pernocta").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and CODE.fullmatch(node.value)
            ):
                found.add(node.value)
    return found


def _documented() -> set[str]:
    spec = (REPO / "docs" / "spec" / "record-format.md").read_text(encoding="utf-8")
    section = spec[spec.index("## 6. Loading and validation") : spec.index("## 7.")]
    return set(re.findall(r"\*\*((?:S|D|K|G|M|RL|RQ)[0-9]+)\*\*", section))


def _glossary() -> set[str]:
    glossary = (REPO / "docs" / "glossary.md").read_text(encoding="utf-8")
    section = glossary[glossary.index("### 3.2 Findings") : glossary.index("### 3.3")]
    return set(re.findall(r"^\| ((?:S|D|K|G|M|RL|RQ)[0-9]+) \|", section, re.MULTILINE))


def test_codes_match_the_spec() -> None:
    assert _emitted() == _documented()
    assert {"G2", "G3"}.isdisjoint(_emitted())  # retired with protocols, never reused


def test_the_glossary_lists_every_code() -> None:
    assert _glossary() == _documented()
