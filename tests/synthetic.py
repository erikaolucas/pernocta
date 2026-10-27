"""Synthetic projects, from a seeded generator: fixtures for caching budgets now, and for
layout later (phase 3, 3b and 3f). The same seed always gives the same project."""

from __future__ import annotations

import random
from pathlib import Path

from pernocta import api
from pernocta.model import Element, Model, Port
from pernocta.model.ids import new_id
from pernocta.model.records import Connection
from pernocta.store import ModelStore


def synthetic_project(root: Path, elements: int, seed: int = 0, depth: int = 3) -> Path:
    """A project of about `elements` elements nested up to `depth` levels, with one input
    and one output on every leaf, and connections between leaves. Returns `pernocta/`."""
    rng = random.Random(seed)
    api.init(root)
    taken: set[str] = set()

    def fresh(prefix: str) -> str:
        key = new_id(prefix, taken, rng)  # pyright: ignore[reportArgumentType]
        taken.add(key)
        return key

    model_elements: dict[str, Element] = {}
    levels: list[list[str]] = [[]]
    for i in range(elements):
        level = min(rng.randrange(depth), len(levels) - 1) if i else 0
        parents = frozenset({rng.choice(levels[level - 1])}) if level else frozenset[str]()
        key = fresh("E")
        model_elements[key] = Element(id=key, name=f"e{i}", parents=parents)
        while len(levels) <= level:
            levels.append([])
        levels[level].append(key)
        if level + 1 < depth and len(levels) == level + 1:
            levels.append([])
    parents_of = {p for e in model_elements.values() for p in e.parents}
    leaves = sorted(k for k in model_elements if k not in parents_of)
    ports: dict[str, Port] = {}
    outputs: list[str] = []
    inputs: list[str] = []
    for leaf in leaves:
        out, into = fresh("P"), fresh("P")
        ports[out] = Port(id=out, element=leaf, name="out", direction="produces")
        ports[into] = Port(id=into, element=leaf, name="into", direction="consumes")
        outputs.append(out)
        inputs.append(into)
    connections: dict[str, Connection] = {}
    for _ in range(len(leaves)):
        key = fresh("C")
        connections[key] = Connection(
            id=key, from_port=rng.choice(outputs), to_port=rng.choice(inputs)
        )
    pernocta = root / "pernocta"
    ModelStore(pernocta).save(Model(elements=model_elements, ports=ports, connections=connections))
    return pernocta
