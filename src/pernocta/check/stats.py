"""How big a model is beside the code it covers (ADR 0031 §2): the ceremony budget's
records per thousand lines of bound code, with the elements bound and planned (P9) and
the unmapped files (D4).

An element with `attrs.external = true`, under whichever kind declares it, stands for
something outside the system: it is counted as external, never as planned. `external` is
an attribute while its meaning settles, not yet a field of its own.

Records are the project's own, in `pernocta/model/` and `pernocta/templates/`;
requirements are intent, not structure, and packs aren't the project's. Bound code is
every line some binding names: a path binding's whole files, a symbol binding's
definitions, each line counted once.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pernocta import files
from pernocta.code.index import CodeIndex, matching_files
from pernocta.model.model import Model
from pernocta.problems import Finding
from pernocta.sets.logic import Answer
from pernocta.store import LoadResult

EXTERNAL = "external"


@dataclass(frozen=True)
class Stats:
    records: Mapping[str, int]  # by record type, `template` for every template record
    elements: int
    bound: int  # elements with a binding that names code
    planned: int  # elements without children whose bindings name none (P9)
    external: int  # elements with `attrs.external = true`
    unmapped: int  # files with code no element binds (D4)
    bound_lines: int

    @property
    def total(self) -> int:
        return sum(self.records.values())

    @property
    def per_thousand(self) -> float | None:
        """Records per thousand lines of bound code, to one decimal; None without code."""
        if not self.bound_lines:
            return None
        return round(self.total * 1000 / self.bound_lines, 1)


def stats(project: LoadResult, index: CodeIndex | None, findings: tuple[Finding, ...]) -> Stats:
    model = project.model
    records = _counts(model)
    if templates := sum(_counts(project.templates).values()):
        records["template"] = templates
    lines: dict[str, set[int]] = {}
    bound: set[str] = set()
    for element in model.elements.values():
        for binding in element.binds:
            if index is not None and _bind(index, binding, lines):
                bound.add(element.id)
    external = {e.id for e in model.elements.values() if e.attrs.get(EXTERNAL) is True}
    planned = sum(
        1 for e in model.elements if e not in bound and e not in external and not model.children(e)
    )
    return Stats(
        records={k: v for k, v in records.items() if v},
        elements=len(model.elements),
        bound=len(bound),
        planned=planned,
        external=len(external),
        unmapped=sum(1 for f in findings if f.code == "D4"),
        bound_lines=sum(len(numbers) for numbers in lines.values()),
    )


def _counts(model: Model) -> dict[str, int]:
    return {
        "element": len(model.elements),
        "port": len(model.ports),
        "connection": len(model.connections),
        "invariant": len(model.invariants),
        "instance": len(model.instances),
        "view": len(model.views),
        "kind": len(model.kinds),
        "type": len(model.types),
    }


def _bind(index: CodeIndex, binding: str, lines: dict[str, set[int]]) -> bool:
    """Add the lines `binding` names to `lines`; whether it names any code."""
    scheme, _, value = binding.partition(":")
    if scheme == "path":
        found = matching_files(index.root, value)
        for path in found:
            lines.setdefault(path, set()).update(range(1, _line_count(index, path) + 1))
        return bool(found)
    resolution = index.resolve(binding)
    if resolution is None or resolution.answer is not Answer.YES:
        return False
    for d in resolution.definitions:
        start, end = d.range.start, d.range.end
        # The end is just after the last character: at a line's start, that line is empty.
        last = end.line - 1 if end.column == 1 and end.line > start.line else end.line
        lines.setdefault(d.file, set()).update(range(start.line, last + 1))
    return True


def _line_count(index: CodeIndex, path: str) -> int:
    try:
        data = files.read_bytes(index.root / path)
    except OSError:
        return 0
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
