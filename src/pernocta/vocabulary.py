"""The core vocabulary (ADR 0013 §6): the only names the core itself defines.

| Name | What it is |
|---|---|
| `any`, `nothing` | The top and bottom types |
| `trigger`, `data`, `unknown` | Connection kinds, for ports, connections and protocol messages |
| `unit` | The top element kind: every element kind refines it |
| `unmodelled` | The virtual input standing for everything a model doesn't show |

Everything else comes from packs (ADR 0014), under owner-first registry names
(`python.call`), or from the project as `custom.*`. A pack also owns the single-segment
name equal to its ID (`http`). So core names can't collide with pack names as long as no
pack takes a core name, `custom` or `path` as its ID (`RESERVED_OWNERS`).
"""

from __future__ import annotations

from typing import Literal

from pernocta.sets.logic import NO, YES, Verdict

ANY_TYPE = "any"
NOTHING_TYPE = "nothing"

ConnectionKind = Literal["trigger", "data", "unknown"]
IsolationKind = Literal["trigger", "data"]
TRIGGER: ConnectionKind = "trigger"
DATA: ConnectionKind = "data"
UNKNOWN: ConnectionKind = "unknown"  # not yet decided; includes any kind added later
CONNECTION_KINDS: tuple[ConnectionKind, ...] = (TRIGGER, DATA, UNKNOWN)
ISOLATION_KINDS: tuple[IsolationKind, ...] = ("trigger", "data")

UNIT = "unit"

UNMODELLED = "unmodelled"

CORE_NAMES = frozenset({ANY_TYPE, NOTHING_TYPE, *CONNECTION_KINDS, UNIT, UNMODELLED})

# The owner of the project's own names (`custom.repository`).
PROJECT = "custom"

# Owners no pack may take: the core's names, the project, and the core's binding scheme
# (`path`, ADR 0004).
RESERVED_OWNERS = CORE_NAMES | {PROJECT, "path"}


def kinds_fit(a: ConnectionKind, b: ConnectionKind) -> Verdict:
    """Whether two kinds can be the same kind: a connection's against each of its ports'.

    Two decided kinds fit exactly when they are equal. `unknown` is one kind not yet
    decided, so it fits anything as a possibility (P14).
    """
    if a == UNKNOWN or b == UNKNOWN:
        return Verdict.unknown("connection kind not decided")
    return YES if a == b else NO


def causes(kind: ConnectionKind) -> Verdict:
    """Whether a connection of this kind makes its consumer act: an edge of the trigger graph.

    Every connection is an edge of the data graph, whatever its kind: that something
    happened is itself information (ADR 0013 §5).
    """
    if kind == UNKNOWN:
        return Verdict.unknown("connection kind not decided")
    return YES if kind == TRIGGER else NO
