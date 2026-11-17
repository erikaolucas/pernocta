"""What tests of every slice share: paths, the example project, and pack locking through
the core rather than through the `packs` slice (ADR 0034 §8)."""

from __future__ import annotations

import os
import shutil
import subprocess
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


def git(root: Path, *args: str) -> str:
    """git in `root`, with a fixed identity and none of the user's configuration."""
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
    }
    done = subprocess.run(["git", *args], cwd=root, env=env, capture_output=True, check=True)
    return done.stdout.decode("utf-8").strip()


def commit_all(root: Path, message: str) -> str:
    """Commit everything in `root`, making it a repository first if it isn't one; returns
    the commit's SHA."""
    if not (root / ".git").exists():
        git(root, "init", "--quiet", "--initial-branch=main")
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "--message", message)
    return git(root, "rev-parse", "HEAD")


# Packages of operation slices for tests of registration and of the interfaces, as the real
# ones in `pernocta.operations` are: `echo` repeats its words, `count` loads the project.
SAMPLE = "tests.support.sample_operations"
CLASHING = "tests.support.sample_operations_clash"
