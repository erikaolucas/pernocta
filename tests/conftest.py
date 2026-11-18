"""Fixtures every slice's tests share, and `-S`/`--slice`, which runs only the tests of the
slices it names (ADR 0034 §8):

    uv run pytest -S check,cli      tests/operations/check/ and tests/interfaces/cli/
    uv run pytest -S mcp -S show    tests/interfaces/mcp/ and tests/operations/show/

A name is an operation slice, an interface (`cli`, `mcp`), or `kernel`, `api` or `system`.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
import tree_sitter
import tree_sitter_python
import tree_sitter_typescript

from pernocta import api, format_version
from pernocta.code import grammars
from tests.support import copy_example, example_session

TESTS = Path(__file__).parent
GROUPS = ("kernel", "api", "system")  # tests/<group>/
LAYERS = ("interfaces", "operations")  # tests/<layer>/<slice>/
_CHOSEN = pytest.StashKey[set[Path]]()  # the directories `-S` chose


def slices() -> dict[str, Path]:
    """Every name `-S` takes, with the directory of its tests."""
    found = {group: TESTS / group for group in GROUPS}
    for layer in LAYERS:
        found |= {d.name: d for d in (TESTS / layer).iterdir() if (d / "__init__.py").is_file()}
    return found


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "-S",
        "--slice",
        action="append",
        default=[],
        metavar="NAMES",
        help="run only the tests of these slices, comma-separated: operations, interfaces "
        "(cli, mcp), kernel, api or system",
    )


def _chosen(config: pytest.Config) -> set[Path]:
    given = cast(list[str], config.getoption("slice"))
    names = {n.strip() for text in given for n in text.split(",")}
    names.discard("")
    known = slices()
    if unknown := sorted(names - known.keys()):
        raise pytest.UsageError(
            f"-S: no slice {', '.join(unknown)}; one of {', '.join(sorted(known))}"
        )
    return {known[n] for n in names}


def pytest_configure(config: pytest.Config) -> None:
    config.stash[_CHOSEN] = _chosen(config)


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    chosen = config.stash.get(_CHOSEN, set[Path]())
    if not chosen or not collection_path.is_relative_to(TESTS):
        return None
    if any(collection_path.is_relative_to(c) or c.is_relative_to(collection_path) for c in chosen):
        return None  # a chosen directory, inside one, or on the way to one
    return True


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    """A session on a copy of the spec's example project, its packs locked."""
    return example_session(tmp_path / "repo")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository holding a copy of the spec's example project, its packs locked."""
    example_session(tmp_path / "repo")
    return tmp_path / "repo"


@pytest.fixture
def example_copy(tmp_path: Path) -> Path:
    """A writable copy of the spec's example project; returns its `pernocta/` directory."""
    return copy_example(tmp_path / "project")


@pytest.fixture
def empty_project(tmp_path: Path) -> Path:
    """A `pernocta/` directory with only a minimal pernocta.toml."""
    target = tmp_path / "project" / "pernocta"
    target.mkdir(parents=True)
    (target / "pernocta.toml").write_text(format_version.LINE, encoding="utf-8")
    return target


@pytest.fixture(autouse=True)
def _grammars() -> Iterator[None]:
    """The Python, TypeScript and TSX grammars from their wheels: tests never fetch grammars."""
    previous = grammars.use(
        grammars.Preloaded(
            {
                "python": tree_sitter.Language(tree_sitter_python.language()),
                "typescript": tree_sitter.Language(tree_sitter_typescript.language_typescript()),
                "tsx": tree_sitter.Language(tree_sitter_typescript.language_tsx()),
            }
        )
    )
    yield
    grammars.use(previous)
