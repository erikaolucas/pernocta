"""The core vocabulary (ADR 0013 §6, ADR 0015 §4): the only names the core itself defines.

| Name | What it is |
|---|---|
| `any`, `nothing` | The top and bottom types |
| `trigger`, `data` | Connection kinds: causation, and influence. Neither refines the other |
| `requires` | Connection kind: a static dependency, *a* needs *b* to build, load or run |
| `unit` | The top element kind: every element kind refines it |
| `unmodelled` | The virtual input standing for everything a model doesn't show |

Everything else comes from packs (ADR 0014), under owner-first registry names
(`python.call`, `concurrency.wait`), or from the project as `custom.*`. A pack also owns
the single-segment name equal to its ID (`http`). So core names can't collide with pack
names as long as no pack takes a core name, `custom` or `path` as its ID
(`RESERVED_OWNERS`).
"""

from __future__ import annotations

from typing import Literal

ANY_TYPE = "any"
NOTHING_TYPE = "nothing"

TRIGGER = "trigger"
DATA = "data"
REQUIRES = "requires"
CONNECTION_KINDS: tuple[str, ...] = (TRIGGER, DATA, REQUIRES)

UNIT = "unit"

UNMODELLED = "unmodelled"

# What a kind can describe (ADR 0015 §1): the two sorts of kinds.
KindSort = Literal["element", "connection"]
KIND_SORTS: tuple[KindSort, ...] = ("element", "connection")

CORE_NAMES = frozenset({ANY_TYPE, NOTHING_TYPE, *CONNECTION_KINDS, UNIT, UNMODELLED})

# The owner of the project's own names (`custom.repository`).
PROJECT = "custom"

# Owners no pack may take: the core's names, the project, and the core's binding scheme
# (`path`, ADR 0004).
RESERVED_OWNERS = CORE_NAMES | {PROJECT, "path"}
