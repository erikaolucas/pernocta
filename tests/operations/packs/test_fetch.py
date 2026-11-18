"""`fetch` (api.md §4.11, ADR 0020): the grammars a project's packs declare, downloaded only
here."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from pernocta import api, format_version
from pernocta.code import grammars
from pernocta.operations.packs.work import fetch
from tests.support import locked

CODE = '''\
"""Names that must be Python identifiers: checked by parsing them."""

from pernocta.packapi import Answer, Domain, Registrar


class Names(Domain):
    id = "pyprobe.names"

    def __init__(self, grammar):
        self.grammar = grammar

    def top(self):
        return None

    def bottom(self):
        return frozenset()

    def meet(self, a, b):
        return b if a is None else a if b is None else a & b

    def join(self, a, b):
        return None if a is None or b is None else a | b

    def leq(self, a, b):
        return Answer.YES if b is None else Answer.NO if a is None else Answer.of(a <= b)

    def is_empty(self, a):
        return Answer.of(a == frozenset())

    def parse(self, text):
        names = frozenset(text.split("+"))
        for name in names:
            root = self.grammar.parse(name).root
            node = root.named_children[0].named_children[0] if root.named_children else None
            if root.has_error or node is None or node.type != "identifier":
                raise ValueError(f"not an identifier: {name!r}")
        return names

    def render(self, value):
        return "+".join(sorted(value))


def register(pack: Registrar) -> None:
    pack.set_domain("pyprobe.names", Names(pack.grammar("python")))
'''


def _pack(tmp_path: Path, grammar: str, code: str = CODE) -> Path:
    root = tmp_path / "packs" / "pyprobe" / "0.1.0"
    (root / "code").mkdir(parents=True)
    (root / "pack.toml").write_text(
        textwrap.dedent(
            """\
            format = "0.18.0"
            id = "pyprobe"
            version = "0.1.0"
            title = "Probe"
            license = "MIT"

            [code]
            entry = "probe:register"
            api = "0.1.0"
            """
        ),
        "utf-8",
    )
    (root / "domains.toml").write_text(
        "# pernocta pack file. Format: docs/spec/record-format.md.\n\n"
        f"{format_version.LINE}\n"
        f'[[domain]]\nname = "pyprobe.names"\ncapabilities = [\n  "set",\n]\n'
        f'grammars = [\n  "{grammar}",\n]\n',
        "utf-8",
    )
    (root / "code" / "probe.py").write_text(code, "utf-8")
    return root


def test_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pack = _pack(tmp_path, "python")
    api.init(tmp_path / "repo")
    config = tmp_path / "repo" / "pernocta" / "pernocta.toml"
    config.write_text(
        config.read_text("utf-8").replace("[packs]\n", '[packs]\npyprobe = "*"\n'), "utf-8"
    )
    session = api.open_project(tmp_path / "repo", pack.parents[1])
    locked(session)
    downloads: list[list[str]] = []

    def download(names: list[str]) -> None:
        downloads.append(names)

    monkeypatch.setattr(grammars.language_pack, "download", download)
    previous = grammars.use(grammars.LanguagePack(tmp_path / "cache"))
    try:
        result = fetch(session)
    finally:
        grammars.use(previous)
    assert (result.fetched, result.present, downloads) == (("python",), (), [["python"]])
    assert result.to_json()["source"].startswith("tree-sitter-language-pack 1.22")
    with pytest.raises(api.UsageError, match="given, not fetched"):
        grammars.use(grammars.Preloaded({}))
        try:
            fetch(session)
        finally:
            grammars.use(previous)
