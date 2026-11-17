# ADR 0030: Two languages first; import edges, D2 and D3, invariants over code, the CI gate, and guided onboarding

**Status:** accepted (2026-11-10, project owner, who chose Python and TypeScript on
2026-10-30, and named the core connection kind `requires`).
**Amended:** 2026-11-16 by [ADR 0034](0034-vertical-slices-cli-first.md): declared `requires`
connections are intent; the 62 lifted by hand are replaced by the extracted graph (§4).
**Amends:** structure-format §0 D-10 (importing existing codebases is no longer
deprioritised); [ADR 0020](0020-reading-code.md) §5 (D2 and D3 arrive on Tree-sitter
import edges, before SCIP); the core vocabulary (core-architecture step 3c) gains the
connection kind `requires`; [ADR 0004](0004-bindings.md) (a TypeScript binding form).
**Amended:** 2026-11-13 (project owner): `requires` arrives first, and constructs like it
are connection kinds (Added on implementation, below).
**Builds on:** [ADR 0014](0014-packs.md), [ADR 0015](0015-kinds-graphs-invariants.md),
[ADR 0028](0028-mcp-server-first.md), [ADR 0029](0029-structural-diffs.md).

## Context

The core is language-agnostic (P10) and stays so. But a product is adopted one language at
a time, and every pack, fixture and friction-log entry so far is Python. The drift findings
that catch architecture erosion, D2 (an undeclared dependency) and D3 (an unsupported
relation), wait for SCIP, which waits for the working store. Import edges, which
Tree-sitter gives today, are what import-linter, dependency-cruiser and Deptrac check, and
they are enough for layering rules in Python and TypeScript.

Nearly all code anyone would point pernocta at already exists. Decision D-10 put import
behind forward modelling, which was right for designing the format and is wrong for
getting a user to a first useful model. Phase 2's exit criterion, a working setup on an
existing repository in under ten minutes with no manual file edits, is the right target
and is not on any current path.

## Decision

### 1. Python and TypeScript

- pernocta develops, tests and documents two language packs, in this repository's
  `packs/`: `python` (existing) and `typescript` (new, covering `.ts`, `.tsx`, `.js`,
  `.jsx` and `.mjs`/`.cjs` through the Tree-sitter grammars for TypeScript and TSX).
- Everything these packs need from the core is designed for any language and offered
  through `pernocta.packapi` (P10, ADR 0020). Other languages are packs others write; none
  is planned here.
- **TypeScript bindings:** `typescript:<module path>[#<export>[.<member>]]`, the module
  path relative to the project root without extension (`src/core/scene#diffScene`). The
  pack resolves relative imports and `tsconfig` `paths`; bare specifiers are external
  packages.
- **A TypeScript fixture** is chosen within a week by the procedure in
  [test-repos.md](../test-repos.md). The paused web client (ADR 0027), kept under
  `portfolio/` from commit `5f0910e`, is one candidate: small, known, and typed strictly.

### 2. Import edges from Tree-sitter

- A new pack capability, **`edges`** (pack-api.md §10): `imports(file)` returns the
  import edges of a file, each from the importing module or definition to the canonical
  name of what is imported, resolved as far as the pack can without a type checker.
  Unresolvable targets are reported as external with the specifier.
- **Calls and references wait for SCIP,** as ADR 0020 says.

### 3. The connection kind `requires`

The core vocabulary gains the connection kind `requires`, beside `trigger` and `data`: a
connection from *a* to *b* of kind `requires` says that *a* needs *b* to be built, loaded or
run. It is the kind of a static dependency edge, which every language has and every
language pack reports; an import is the evidence a language pack finds for it, and the
name says what the edge means rather than how it was found (project owner). Lifting an edge needs a kind all packs share, and layering invariants are
properties of this one graph. Packs may refine it (`python.import` refines `requires`); the core defines
only the name and that it is a connection kind.

### 4. Lifting, and findings D2 and D3

- An import edge from module *a* to module *b* **lifts** to the elements that bind *a* and
  *b* (the most specific binding wins, ADR 0004); edges inside one element are internal and
  dropped. Lifted edges form the **extracted `requires` graph**, derived, never written.
- **D2, undeclared dependency** (warning): a lifted edge between two elements with no
  connection of kind `requires` between them or between ancestors that expose them. Info while
  either element is before `implementation` (ADR 0019).
- **D3, unsupported relation** (warning): a connection of kind `requires` with no lifted edge
  behind it, unless the connection says `asserted = true`. Info before `implementation`.
- **`asserted`** is a boolean on connections, the one escape hatch for wiring the code does
  not show. How runtime and configured wiring is modelled is left open on purpose, to be
  decided from usage.

### 5. Invariants hold against the code too

`no_path` and `no_cycle` over the `requires` kind are checked on the model's graph, as today,
**and on the extracted graph**. A layering rule ("`domain` never reaches `infrastructure`")
therefore holds against the code even where the model has no connections at all: an
element per layer, bound by package, plus one invariant, is a complete architecture test.
G10 says which graph the violation is in.

### 6. The CI gate

A GitHub Actions workflow, written by `init --guided` as a template the person confirms:

- on push and pull request: `pernocta pack fetch`, then `pernocta check --format sarif`
  uploaded to code scanning, failing the job on errors;
- on pull request: `pernocta diff <base> --format markdown` posted as one comment, updated
  in place on later pushes (ADR 0029).

The SARIF output is a small exporter over findings (phase 2's table); each finding code
is a rule, with the record and code locations as results.

### 7. Guided onboarding

`pernocta init --guided` on an existing repository, following P5:

1. **Detect:** languages from `pyproject.toml`, `setup.cfg`, `package.json` and
   `tsconfig.json`; top-level packages and source directories; CI; `CLAUDE.md`,
   `AGENTS.md` and `.mcp.json`.
2. **Propose:** `pernocta.toml` listing the packs; one element per top-level package or
   source directory, bound by `python:<package>` or `typescript:<directory>`, under one
   root element; a root view; the MCP registration (ADR 0028 §3) and the workflow above.
   Every file to be written is shown.
3. **Apply** after confirmation; dry run by default when not interactive.
4. **Verify:** `pernocta doctor`, minimal: packs installed and locked, grammars fetched,
   every binding resolves, the workflow parses.
5. **Remove:** `pernocta init --remove` deletes exactly what was written.

Target: under ten minutes, no source edits. LLM-assisted import, which proposes finer
structure, remains phase 4.

## Consequences

- **packs/typescript/** and its tests; `packs/python/` gains `imports`.
- **pack-api.md §10** `edges`; **record-format:** `requires` in the core vocabulary,
  `asserted` on connections, D2 and D3 in §6 with the gradings above.
- **check/edges.py** (lifting, D2, D3) and invariants over the extracted graph.
- **export sarif**, the workflow template, `init --guided`, `init --remove`, `doctor`.
- **structure-format D-10** is revised: forward modelling and import are both on the path.
- **Dogfooding** (ADR 0028 §4) gets its invariants from §5 at once.
- **Measurement** ([ADR 0031](0031-measurement-before-features.md)): D2 and D3 noise is
  the first number the replay harness produces, and their default severities are tuned
  from it before anything else is added to them.

## Added on implementation: `requires` first (2026-11-13)

- **The core vocabulary gains `requires`** (record-format revision 16) before the rest of
  this ADR, so that pernocta's own model carries its dependency graph now (project owner).
  The 62 edges were lifted by hand from the imports between the elements' bound files,
  as §4 will do: one connection of kind `requires` and type `nothing` for each, from a
  `requires` port to a `provides` port. `phase` says when the import happens: `load` at
  module level, `run` inside a function, `build` for type hints only. Until §2 and §4
  land, nothing checks these connections against the code.
- **Constructs like `requires` are connection kinds** (project owner): a new sort of
  relation between elements is a connection kind, with its own graph and the invariants
  over it, not a record type of its own.
- **What the graph shows already:** cycles between `store` and `registry`, `code` and
  `registry`, and `store` and `requirements` (the last broken at load by imports inside
  functions), and `text` importing `pernocta.check` for `Stats`, past the API. A
  `no_cycle` invariant over `requires` would report the first three, once there is a
  decision about them.
