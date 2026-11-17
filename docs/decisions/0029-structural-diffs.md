# ADR 0029: Structural diffs

**Status:** accepted (2026-11-10, project owner, who set the priority on 2026-10-30).
**Amended:** 2026-11-16 by [ADR 0034](0034-vertical-slices-cli-first.md): formats come in the order
text, JSON, Markdown (tables, without the Mermaid flowchart), LikeC4; `status`, `log` and
`show <ref>@<rev>` join `diff`.
**Builds on:** api.md §4.13 (revisions and their diffs), [ADR 0028](0028-mcp-server-first.md),
[ADR 0027](0027-exported-diagrams-gui-paused.md) (the formats a diff is drawn in).
**Amends:** phase 3's deferral of batch writes (they arrive here as `apply`).

## Context

A person working with an agent reviews far more code than they write. FOUNDING §1 says
code is examined only when needed; what is examined instead is the change at the level of
structure and intent. Nothing produces that today. The session's revisions (phase 3, 3c)
already compute, between two loads, the records added, changed and removed and the
findings added and resolved, but only for one working tree over time, never between two
git revisions, and never for a change that has not been written yet.

FOUNDING P8 says agents propose and people accept. The unit of a proposal is a structural
change: a new element, a new connection, a requirement to satisfy. Today the only way to
show one is to write it.

## Decision

### 1. A `diff` operation between two states

`diff(base, head)` compares two **states** of a project. A state is one of:

- the **working tree**, the default `head`;
- a **git revision**, by ref or SHA, the default `base` being `HEAD`; the store reads its
  blobs through `git cat-file --batch`, for the model (`pernocta/`), the packs lock and
  every file the project's language packs include, so bindings resolve against that
  revision's code;
- a **proposal:** a list of changes in the shape `create`, `update`, `remove` and
  `use_template` already take, applied in memory to `head` and never written.

The files layer (`src/pernocta/files.py`) already records what a load reads; a git tree
becomes a second source behind the same interface, cached by blob hash like everything
else. Packs come from the packs directory at their locked versions in either state.

### 2. What a diff contains

| Part | Content |
|---|---|
| **Records** | Added, removed and changed records of every type, with field-level changes, as revisions report them today |
| **Scope** | The elements whose bound code changed between the states, whether or not the model changed. A pull request that touches only code still says which elements it touched, and which changed files belong to no element |
| **Bindings** | Bindings that newly resolve, stop resolving, or resolve to different code |
| **Requirements** | Requirements whose coverage changed: newly satisfied, no longer satisfied, sections added or removed; requirement text changes as a file diff reference, not reproduced |
| **Findings** | Findings added and resolved, with their severities |
| **Invariants** | Invariants whose graph gained or lost an edge, and whether each now holds, is possibly violated, or is violated |
| **Lifecycle** | Elements whose `lifecycle_status` changed |

Everything is sorted by ID and the output is byte-identical for the same inputs (P7).

### 3. Formats

- **JSON**, with a schema generated like every API result, for agents and scripts.
- **Text**, for the terminal.
- **Markdown**, for pull request comments: a summary, the tables above as needed, and one
  Mermaid flowchart of the view the diff is drawn in, with `classDef` for added, removed
  and changed elements and edges. Unchanged parts are drawn in grey so the change has a
  context.
- **LikeC4**: the export of ADR 0027 with tags `added`, `removed` and `changed` and a style
  rule for each, so the LikeC4 viewer shows the diff on the full model. Decided on
  2026-11-13 (project owner): an added element is green and a removed one red, both with a
  dotted border and partial opacity; a relation the diff touches has a dotted line, where
  lines are otherwise solid. Findings keep colour as their channel (ADR 0027), so border
  and opacity tell a removal from an error; a border alone never tells anything apart,
  being too faint to read. What `changed` looks like is open.

The view a diff is drawn in is the root view by default, or `--view <name>`. Elements the
diff touches that the view does not draw are listed, not drawn.

### 4. Proposals and `apply`

- An agent calls `diff` with a proposal to see what its change would do and which findings
  it would add, before writing anything. That is the structural plan a person approves.
- `apply(changes)` then writes the same list as one batch: validated as a whole, refused as
  a whole if the result would not load or if any file changed meanwhile (`StaleWrite`),
  and written through the store like the single writes. Batch writes, deferred in phase 3,
  arrive here because a proposal is a batch.
- The MCP prompt `propose_structure` (ADR 0028) uses exactly this pair.

### 5. Where diffs are used

1. **Pull request review:** `pernocta diff origin/main --format markdown`, posted as a
   comment by the workflow of [ADR 0030](0030-two-languages-import-edges-ci-gate.md).
2. **An agent's self-check:** after editing, `diff HEAD` says which elements it touched;
   elements outside the approved proposal are out of scope.
3. **Review agents:** the structural diff instead of the code diff as their first input.
4. **Later, provenance:** the diff's summary is the content of ADR 0001's commit trailers,
   when the change journal is built.

## Consequences

- **api.md:** §4.17 `diff` and `apply`; §4.13 revisions reuse the record and finding parts.
- **cli.md:** `pernocta diff [<base>] [<head>] [--view <name>] [--format json|text|markdown|likec4]`
  and `pernocta apply <file>`.
- **store:** a read-only git tree source beside the working tree, behind `files.py`.
- **The "scope" part needs the code index** of ADR 0020 at both states, which the cache
  already keys by content, so a diff costs one extra load.
- **Measurement** ([ADR 0031](0031-measurement-before-features.md)): the friction log
  records whether reviewers read the structural diff before the code diff, and whether
  agents' out-of-scope edits fall once they run `diff HEAD`.
