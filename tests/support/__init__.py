"""What tests of every slice share: paths, the example project, and pack locking through
the core rather than through the `packs` slice (ADR 0034 §8)."""

from __future__ import annotations

import shutil
from pathlib import Path

from pernocta import api, format_version
from pernocta.project import lock_packs
from pernocta.store.files import HEADER

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "docs" / "spec" / "examples" / "records" / "pernocta"
PACKS = REPO / "tests" / "packs" / "quakelog"  # stand-ins for the packs the example lists
PERSON = api.Actor("person", "tester")
# A model file's header and format version: `PREAMBLE + "\n" + records` is canonical.
PREAMBLE = HEADER + "\n" + format_version.LINE


def locked(session: api.Session) -> None:
    """Lock the project's packs, as a fixture does: through the core, not the `packs` slice,
    so a slice's tests don't depend on another slice (ADR 0034 §8)."""
    lock_packs(session.dir, session.packs_dir)


def copy_example(root: Path) -> Path:
    """A copy of the example project, with the code it binds to, in `root`; returns its
    `pernocta/` directory."""
    shutil.copytree(EXAMPLE.parent / "src", root / "src")
    shutil.copytree(EXAMPLE, root / "pernocta")
    return root / "pernocta"


def example_session(root: Path) -> api.Session:
    """A session on a copy of the example project in `root`, its packs locked."""
    copy_example(root)
    session = api.open_project(root, PACKS)
    locked(session)
    return session


# Packages of operation slices for tests of registration and of the interfaces, as the real
# ones in `pernocta.operations` are: `echo` repeats its words, `count` loads the project.
SAMPLE = "tests.support.sample_operations"
CLASHING = "tests.support.sample_operations_clash"
