"""pernocta's level layout against ELK's layered layout, on random graphs (ADR 0022 §10).

    npm install --prefix tools/elk elkjs@0.9.3      # once; tools/elk/ isn't committed
    uv run python tools/elk_yardstick.py [--elk DIR]

Development only: never shipped, and nothing depends on it. It reports, per graph, the
crossings and the length outliers (routes outside [L/2, 2L]) of both layouts, with edges
leaving the right side of their source and entering the left side of their target. The
graphs and pernocta's side are in tests/synthetic.py, so tests can hold the thresholds.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from synthetic import laid_out_routes, length_outliers, level_graphs

from pernocta.layout.cost import crossings
from pernocta.layout.shapes import Point

HERE = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elk", type=Path, default=HERE / "elk", help="where elkjs is installed")
    parser.add_argument("--graphs", type=int, default=10)
    parser.add_argument("--size", type=int, default=20)
    options = parser.parse_args()
    cases = level_graphs(options.graphs, options.size)
    exported = [
        {
            "nodes": [{"id": k, "width": w, "height": h} for k, (w, h) in sorted(g.sizes.items())],
            "edges": [list(e) for e in g.edges],
        }
        for g in cases
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(exported, handle)
    output = subprocess.run(
        ["node", str(HERE / "elk_yardstick.mjs"), handle.name],
        capture_output=True,
        text=True,
        check=True,
        cwd=options.elk,
    ).stdout
    elk = [[[Point(int(x), int(y)) for x, y in r] for r in g] for g in json.loads(output)]
    totals = [0, 0, 0, 0]
    for n, (case, theirs) in enumerate(zip(cases, elk, strict=True)):
        mine = laid_out_routes(case)
        row = [crossings(mine), crossings(theirs), length_outliers(mine), length_outliers(theirs)]
        totals = [t + r for t, r in zip(totals, row, strict=True)]
        print(f"graph {n}: " + _row(row))
    print("in all:  " + _row(totals))


def _row(row: list[int]) -> str:
    crossed = f"crossings {row[0]:3} (ELK {row[1]:3})"
    return f"{crossed}, outliers {row[2]:3} (ELK {row[3]:3})"


if __name__ == "__main__":
    main()
