from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
import tree_sitter
import tree_sitter_python

from pernocta.api import Session
from pernocta.code import grammars
from pernocta.project import lock_packs

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "docs" / "spec" / "examples" / "records" / "pernocta"


def locked(session: Session) -> None:
    """Lock the project's packs, as a fixture does: through the core, not the `packs` slice,
    so a slice's tests don't depend on another slice (ADR 0034 §8)."""
    lock_packs(session.dir, session.packs_dir)


def copy_example(root: Path) -> Path:
    """A copy of the example project, with the code it binds to, in `root`; returns its
    `pernocta/` directory."""
    shutil.copytree(EXAMPLE.parent / "src", root / "src")
    shutil.copytree(EXAMPLE, root / "pernocta")
    return root / "pernocta"


@pytest.fixture
def example_copy(tmp_path: Path) -> Path:
    """A writable copy of the spec's example project; returns its `pernocta/` directory."""
    return copy_example(tmp_path / "project")


@pytest.fixture
def empty_project(tmp_path: Path) -> Path:
    """A `pernocta/` directory with only a minimal pernocta.toml."""
    target = tmp_path / "project" / "pernocta"
    target.mkdir(parents=True)
    (target / "pernocta.toml").write_text("format = 1\n", encoding="utf-8")
    return target


@pytest.fixture(autouse=True)
def _python_grammar() -> Iterator[None]:
    """The Python grammar from the `tree-sitter-python` wheel: tests never fetch grammars."""
    previous = grammars.use(
        grammars.Preloaded({"python": tree_sitter.Language(tree_sitter_python.language())})
    )
    yield
    grammars.use(previous)
