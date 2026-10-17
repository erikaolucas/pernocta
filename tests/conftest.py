from __future__ import annotations

import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "docs" / "spec" / "examples" / "records" / "pernocta"


@pytest.fixture
def example_copy(tmp_path: Path) -> Path:
    """A writable copy of the spec's example project; returns its `pernocta/` directory."""
    target = tmp_path / "project" / "pernocta"
    shutil.copytree(EXAMPLE, target)
    return target


@pytest.fixture
def empty_project(tmp_path: Path) -> Path:
    """A `pernocta/` directory with only a minimal pernocta.toml."""
    target = tmp_path / "project" / "pernocta"
    target.mkdir(parents=True)
    (target / "pernocta.toml").write_text("format = 1\n", encoding="utf-8")
    return target
