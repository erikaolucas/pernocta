// ELK's layered layout of graphs given as JSON, for tools/elk_yardstick.py. Development
// only: never shipped, and nothing depends on it (ADR 0022 §10).
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

// elkjs is installed where the script is run from (tools/elk/), not next to it.
const require = createRequire(`${process.cwd()}/`);
const ELK = require("elkjs/lib/elk.bundled.js");

const graphs = JSON.parse(readFileSync(process.argv[2], "utf8"));
const elk = new ELK();
const results = [];
for (const graph of graphs) {
  const laid = await elk.layout({
    id: "root",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.edgeRouting": "ORTHOGONAL",
      "elk.spacing.nodeNode": "2",
      "elk.layered.spacing.nodeNodeBetweenLayers": "12",
    },
    children: graph.nodes.map((n) => ({ id: n.id, width: n.width, height: n.height })),
    edges: graph.edges.map((e, i) => ({ id: `e${i}`, sources: [e[0]], targets: [e[1]] })),
  });
  results.push(
    laid.edges.map((e) => {
      const s = e.sections[0];
      return [s.startPoint, ...(s.bendPoints ?? []), s.endPoint].map((p) => [p.x, p.y]);
    }),
  );
}
console.log(JSON.stringify(results));
