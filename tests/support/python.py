"""A small Python project with the real Python pack (`packs/python/`), for the tests of the
pack and of what reads bound code."""

from __future__ import annotations

from pathlib import Path

from pernocta import api
from tests.support import REPO, locked
from tests.support.records import add

PACKS = REPO / "packs"  # the real packs, not stand-ins

STORE = '''\
"""Storage."""

import sqlite3
from dataclasses import dataclass

LIMIT = 10


@dataclass
class Stats:
    inserted: int = 0


class Store:
    kind = "sqlite"

    def __init__(self) -> None:
        self.db = None

    async def put(self, item):
        def helper():
            pass
        return item

    class Error(Exception):
        pass


if sqlite3.sqlite_version:
    FAST = True
else:
    FAST = False
'''

UTIL = """\
def first():
    pass


def second():
    pass
"""


def python_project(root: Path) -> api.Session:
    """`src/app/` (store.py, util.py) and `data/schema.sql`, in a project using the Python
    pack for `src/**/*.py`."""
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "__init__.py").write_text("", "utf-8")
    (root / "src" / "app" / "store.py").write_text(STORE, "utf-8")
    (root / "src" / "app" / "util.py").write_text(UTIL, "utf-8")
    (root / "data").mkdir()
    (root / "data" / "schema.sql").write_text("create table t (x);\n", "utf-8")
    api.init(root)
    configure(root, 'include = ["src/**/*.py"]\nroots = ["src"]\n')
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def configure(root: Path, pack_table: str) -> None:
    """The project's `[pack.python]` table."""
    config = root / "pernocta" / "pernocta.toml"
    text = config.read_text("utf-8")
    head = text.split("[pack.python]")[0]
    if 'python = "*"' not in head:
        head = head.replace("[packs]\n", '[packs]\npython = "*"\n', 1)
    config.write_text(head.rstrip("\n") + "\n\n[pack.python]\n" + pack_table, "utf-8")


def element(session: api.Session, name: str, *binds: str, status: str | None = None) -> str:
    """A top-level element bound to `binds`; returns its ID."""
    fields: dict[str, object] = {"name": name, "binds": list(binds)}
    if status is not None:
        fields["lifecycle_status"] = status
    return add(session, "element", fields)
