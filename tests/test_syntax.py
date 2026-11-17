"""Reading code (ADR 0020): grammars fetched explicitly, never during a check, and syntax
trees and queries as pack code sees them (pack-api.md §8). The grammar comes from the
`tree-sitter-python` wheel, so no test uses the network."""

from __future__ import annotations

import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import tree_sitter
import tree_sitter_python
from conftest import locked

from pernocta import api
from pernocta.code import grammars
from pernocta.code.syntax import Grammar, Position, Range
from pernocta.operations.packs.work import fetch
from pernocta.registry.code import Registrar, load_code
from pernocta.sets.domain import DomainFailure
from pernocta.store.packs import load_pack

PYTHON = tree_sitter.Language(tree_sitter_python.language())


@pytest.fixture
def python() -> Iterator[None]:
    previous = grammars.use(grammars.Preloaded({"python": PYTHON}))
    yield
    grammars.use(previous)


@pytest.fixture
def no_grammars() -> Iterator[None]:
    previous = grammars.use(grammars.Preloaded({}))
    yield
    grammars.use(previous)


SOURCE = """\
class Store:
    \"\"\"Événements.\"\"\"

    def put(self, évent):
        return évent


def helper():
    pass
"""


def test_parse_and_positions(python: None) -> None:
    tree = Grammar("python").parse(SOURCE)
    store, helper = tree.root.named_children
    assert (store.type, store.field("name").text) == ("class_definition", "Store")  # type: ignore[union-attr]
    assert store.range == Range(Position(1, 1), Position(5, 21))
    put = store.field("body").named_children[1]  # type: ignore[union-attr]
    name = put.field("name")
    assert name is not None and name.text == "put"
    parameters = put.field("parameters")
    assert parameters is not None
    # Columns count code points: "évent" is 5 of them, though 6 bytes.
    (_, event) = parameters.named_children
    assert event.text == "évent"
    assert event.range == Range(Position(4, 19), Position(4, 24))
    assert store.range.contains(put.range) and not put.range.contains(store.range)
    assert helper.range.start == Position(8, 1)
    assert name.parent == put and name.parent is not put
    assert len({name, put.field("name")}) == 1
    assert not tree.root.has_error
    assert Grammar("python").parse("def (:\n").root.has_error


def test_queries(python: None) -> None:
    grammar = Grammar("python")
    tree = grammar.parse(SOURCE)
    query = grammar.query(
        "(class_definition name: (identifier) @class)"
        " (function_definition name: (identifier) @function)"
    )
    assert [(n, node.text) for n, node in query.captures(tree.root)] == [
        ("class", "Store"),
        ("function", "put"),
        ("function", "helper"),
    ]
    matches = query.matches(tree.root)
    assert [m.pattern for m in matches] == [0, 1, 1]
    assert matches[1].captures["function"][0].text == "put"
    with pytest.raises(ValueError, match="not a valid query"):
        grammar.query("(no_such_node) @x")


def test_an_unavailable_grammar_is_a_lookup_error(no_grammars: None) -> None:
    grammar = Grammar("python")
    assert not grammar.available
    with pytest.raises(LookupError):
        grammar.parse("x = 1\n")
    refused = Grammar("python", refusal="not declared")
    with pytest.raises(LookupError, match="not declared"):
        refused.query("(identifier) @x")


def test_the_language_pack_never_downloads_outside_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("downloaded outside fetch")

    monkeypatch.setattr(grammars.language_pack, "download", no_network)
    monkeypatch.setattr(grammars.language_pack, "get_language", no_network)
    source = grammars.LanguagePack(tmp_path / "cache")
    assert source.available() == frozenset()
    with pytest.raises(grammars.GrammarUnavailable, match="isn't fetched"):
        source.load("python")
    with pytest.raises(grammars.GrammarUnavailable, match="no grammar 'cobol_2077'"):
        source.load("cobol_2077")

    fetched: list[list[str]] = []

    def download(names: list[str]) -> None:
        fetched.append(names)

    monkeypatch.setattr(grammars.language_pack, "download", download)
    assert source.fetch(["python", "rust", "python"]) == (["python", "rust"], [])
    assert fetched == [["python", "rust"]]
    with pytest.raises(grammars.GrammarUnavailable):
        source.fetch(["cobol_2077"])


# ---- a pack that reads code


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
            format = 1
            id = "pyprobe"
            version = "0.1.0"
            title = "Probe"
            license = "MIT"

            [code]
            entry = "probe:register"
            api = 1
            """
        ),
        "utf-8",
    )
    (root / "domains.toml").write_text(
        "# pernocta pack file. Format: docs/spec/record-format.md, version 1.\n\n"
        f'[[domain]]\nname = "pyprobe.names"\ncapabilities = [\n  "set",\n]\n'
        f'grammar = "{grammar}"\n',
        "utf-8",
    )
    (root / "code" / "probe.py").write_text(code, "utf-8")
    return root


def test_pack_code_reads_code_through_the_pack_api(tmp_path: Path, python: None) -> None:
    pack = load_pack(_pack(tmp_path, "python")).pack
    assert pack.domains["pyprobe.names"].grammar == "python"
    loaded = load_code(pack)
    assert loaded.findings == ()
    names = loaded.implementations["pyprobe.names"]
    assert names.parse("store+put") == frozenset({"store", "put"})
    with pytest.raises(ValueError, match="not an identifier"):
        names.parse("store+1x")


def test_a_grammar_that_isnt_fetched_makes_answers_unknown(
    tmp_path: Path, no_grammars: None
) -> None:
    pack = load_pack(_pack(tmp_path, "python")).pack
    loaded = load_code(pack)
    (finding,) = loaded.findings
    assert (finding.code, str(finding.severity)) == ("K15", "warning")
    assert "pernocta pack fetch" in finding.message
    assert finding.location.field == "grammar"
    with pytest.raises(DomainFailure, match="isn't available"):
        loaded.implementations["pyprobe.names"].parse("store")


def test_a_grammar_pernocta_doesnt_have(tmp_path: Path, python: None) -> None:
    pack = load_pack(_pack(tmp_path, "cobol_2077")).pack
    codes = [(f.code, str(f.severity)) for f in load_code(pack).findings]
    assert ("K15", "error") in codes
    # The code asks for `python`, which no domain declares now: refused (K12).
    assert ("K12", "error") in codes


def test_registrar_grammars_are_declared(python: None) -> None:
    registrar = Registrar("pyprobe", {})
    grammar = registrar.grammar("python")
    assert registrar.grammar("python") is grammar
    assert registrar.problems == ["uses grammar 'python', which no domain in domains.toml declares"]
    assert not grammar.available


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
