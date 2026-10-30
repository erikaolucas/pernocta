"""Differences between two scenes of a view (ADR 0023 §3): what changed, keyed by record ID,
so a frontend redraws only that."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

type Json = dict[str, Any]

# Each keyed part of a scene, and how its items are keyed.
KEYS: Mapping[str, Callable[[Json], str]] = {
    "boxes": lambda item: item["element"],
    "ports": lambda item: item["port"],
    "edges": lambda item: ",".join(item["connections"]),
    "regions": lambda item: ",".join(item["boxes"]),
    "outlines": lambda item: item["instance"],
}
WHOLE = ("name", "of", "fallbacks", "problems", "metrics", "names", "style")  # sent whole


def full(scene: Json) -> Json:
    """The first difference a stream sends for a view: everything in `set`, in order."""
    found: Json = {"view": scene["view"], "revision": scene["revision"], "mode": scene["mode"]}
    found["full"] = True
    for part in KEYS:
        found[part] = {"set": list(scene[part]), "remove": []}
    for part in WHOLE:
        found[part] = scene[part]
    return found


def difference(old: Json, new: Json) -> Json | None:
    """What a client showing `old` needs to show `new`; None when nothing changed."""
    if old.get("mode") != new.get("mode") or old.get("view") != new.get("view"):
        return full(new)
    found: Json = {"view": new["view"], "revision": new["revision"], "mode": new["mode"]}
    found["full"] = False
    changed = False
    for part, key in KEYS.items():
        before = {key(item): item for item in old[part]}
        after = {key(item): item for item in new[part]}
        added = [
            after[k] for k in sorted(after) if _canonical(before.get(k)) != _canonical(after[k])
        ]
        removed = [_unkey(part, k) for k in sorted(before.keys() - after.keys())]
        found[part] = {"set": added, "remove": removed}
        if list(before) != list(after):  # the order is the drawing order
            found[part]["order"] = [_unkey(part, k) for k in after]
        changed = changed or bool(added or removed)
    for part in WHOLE:
        found[part] = new[part]
        changed = changed or old[part] != new[part]
    return found if changed else None


def apply(scene: Json, change: Json) -> Json:
    """`scene` with a difference applied: what a client does, for tests and for clients
    that keep scenes in Python."""
    if change.get("full"):
        result: Json = {k: change[k] for k in ("view", "revision", "mode")}
        for part in KEYS:
            result[part] = list(change[part]["set"])
        for part in WHOLE:
            result[part] = change[part]
        return result
    result = dict(scene)
    result["revision"] = change["revision"]
    for part, key in KEYS.items():
        removed = {_key(part, r) for r in change[part]["remove"]}
        items = {key(i): i for i in scene[part] if key(i) not in removed}
        items |= {key(item): item for item in change[part]["set"]}
        order = change[part].get("order")
        keys = list(items) if order is None else [_key(part, k) for k in order]
        result[part] = [items[k] for k in keys]
    for part in WHOLE:
        result[part] = change[part]
    return result


def _canonical(item: object) -> str:
    return json.dumps(item, sort_keys=True)


def _unkey(part: str, key: str) -> object:
    """A removed item's key as the client sees it: a list of IDs for edges and regions."""
    return key.split(",") if part in ("edges", "regions") else key


def _key(part: str, removed: object) -> str:
    if isinstance(removed, list):
        return ",".join(str(r) for r in removed)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return str(removed)
