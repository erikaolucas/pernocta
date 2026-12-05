# ADR 0030: Two languages first; import edges, D2 and D3, invariants over code, the CI gate, and guided onboarding

**Status:** accepted (2026-11-10, project owner, who chose Python and TypeScript on
2026-10-30, and named the core connection kind `requires`).
**Amended:** 2026-11-16 by [ADR 0034](0034-vertical-slices-cli-first.md): declared `requires`
connections are intent; the 62 lifted by hand are replaced by the extracted graph (§4).
**Amended:** 2026-12-04 by [ADR 0038](0038-init-as-pattern-matching.md): guided onboarding
proposes structure finer than one element per package, by matching templates, without an
LLM (§7); and calls and data flow are read from syntax, as imports are (§2).
**Amends:** structure-format §0 D-10 (importing existing codebases is no longer
deprioritised); [ADR 0020](0020-reading-code.md) §5 (D2 and D3 arrive on Tree-sitter
import edges, before SCIP); the core vocabulary (core-architecture step 3c) gains the
connection kind `requires`; [ADR 0004](0004-bindings.md) (a TypeScript binding form).
**Amended:** 2026-11-13 (project owner): `requires` arrives first, and constructs like it
are connection kinds (Added on implementation, below).
**Amended:** 2026-11-17 (project owner): `asserted` is an attribute, and an import an
invariant forbids is finding D10 (below).
**Builds on:** [ADR 0014](0014-packs.md), [ADR 0015](0015-kinds-graphs-invariants.md),
[ADR 0028](0028-mcp-server-first.md), [ADR 0029](0029-structural-diffs.md).

## Context

The core is language-agnostic (P10) and stays so. But a product is adopted one language at
a time, and every pack, fixture and friction-log entry so far is Python. The drift findings
that catch architecture erosion, D2 (an undeclared dependency) and D3 (an unsupported
connection), wait for SCIP, which waits for the working store. Import edges, which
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
- **D3, unsupported connection** (warning): a connection of kind `requires` with no lifted edge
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

## Added on implementation: import edges (2026-11-17, ADR 0034 step 6, first part)

- **Format 0.18.0** (ADR 0035): the capability `edges`, which needs `binding`, since an
  import names its domain's bindings' symbols; and a domain's `grammar` became `grammars`,
  a set, so the TypeScript pack can read `.ts` with `typescript` and `.tsx` with `tsx`
  (project owner). The pack API is 0.1.0. `tools/migrate_0_18.py` migrated the
  repository's files.
- **§2's `imports(file)`** is an `EdgeScheme`, registered with `pack.edges(name, scheme)`
  (pack-api.md §10). An `Import` has a `source` (the module or definition it is written
  in), `targets` (what it may name, most specific first), the `specifier` as written, a
  `range` and a `phase` (`load`, `run`, `build`), the phases the hand-lifted connections
  already used. The pack lists what a name could be; the core takes the first target the
  binding scheme resolves in the project, and none means outside it. A name a module only
  re-exports falls back to the module.
- **The code index** reads each included file once, for definitions and imports, and keeps
  the imports by file, with the files whose imports are unknown.
- **Python** (`packs/python/`): `import` and `from … import`, relative imports from the
  file's package, `run` inside functions, `build` under `if TYPE_CHECKING:`, from the
  class, function or method they are written in. On pernocta itself: 1,817 imports in 132
  files.
- **TypeScript** (`packs/typescript/`, new): bindings `typescript:<module>[#<export>[.<member>]]`
  as §1 says, with a module path that names no file naming its directory's `index`;
  definitions are the module, its exports, exported namespaces' members and exported
  classes' members. Imports: `import`, `import … = require()`, `export … from`, `require()`
  and `import()`, with type-only imports `build`. Specifiers resolve relative to the file
  and through `[pack.typescript] paths` and `base_url`, which play tsconfig's part; reading
  `tsconfig.json` itself needs the core to give packs a file besides the one they read, and
  waits. A `.js`-style extension is read as the module it compiles from.
- **Not yet:** lifting to elements, D2, D3 and `asserted` (§4); invariants and coupling
  over the extracted graph (§5, ADR 0034 §7). The TypeScript fixture of §1 is still to be
  chosen; the pack's tests use a synthetic project. The `tree-sitter-typescript` grammar
  pernocta's tests load (0.23.2) doesn't parse TypeScript 5's `export type * from`.

## Amended: `asserted` as an attribute, and D10 (2026-11-17, project owner)

- **`asserted` is an attribute,** `attrs.asserted = true` on a connection, under whichever
  kind declares it, as `external` is on elements ("attributes first"). It says the
  dependency is declared on purpose although the code shows no import for it: code loaded
  by path, plugins found through entry points, injected collaborators, classes named in
  configuration, calls to another process. D3 skips a connection that has it. It is not a
  field, and the format doesn't change for it.
- **D10, a dependency the code has that an invariant forbids** (§5): `no_path` and
  `no_cycle` over a kind that `requires` is, or refines, are checked on the extracted graph,
  and a path there is D10, not G10. G10 stays the finding for the model's own graph. D10 is
  drift, with its own fix, and is filtered and reported (SARIF) as a rule of its own; it
  shows the path with the imports along it.
  - **The graph is the imports alone.** Asserted connections aren't added to it: they are
    in the model's graph already, where G10 checks them.
  - **Grading:** a path of imports that chain file to file (each import written in the file
    the one before it lands in, a file being loaded whole) is a fact: error. A path that
    only connects once imports are grouped by element, entering an element through one
    file and leaving through another, is a possible violation: warning. Info while an
    element on the path is before `implementation` (ADR 0019).
  - **Membership:** an element is covered when it, or an ancestor, is a member of the
    invariant's `from`, `to` or `within`; paths through `unless_through` don't count. A
    port stands for nothing in the extracted graph, since an import names no port.
  - **Type-only imports** (`build`) are dependencies like the rest, as layering tools
    usually treat them.
- **D2 beside D10:** where one undeclared lifted edge alone completes a D10 path, D10
  replaces its D2, whose fix, declaring the connection, would be wrong there. Undeclared
  edges along longer paths keep their D2. ADR 0031's measurement says whether that is
  enough.

## Added on implementation: lifting, D2, D3 and D10 (2026-11-17, ADR 0034 step 6, second part)

- **Ownership** (ADR 0004's rules) moved out of the binding check into
  `pernocta.code.ownership`, so the binding check (D8) and lifting share one answer to
  "who owns this code".
- **Lifting** (`pernocta.code.lifting`): each import runs from a place to a place, an
  element and a file, its source's owner and its target's. Imports of something outside
  the project, and from or to code with no single owner, aren't lifted. Imports inside one
  element are kept, since D10's paths run along them.
- **D2 and D3** (`pernocta.check.edges`) as §4 says, with the gradings of record-format
  §6. A connection covers a lifted edge between descendants of its elements, so a
  connection between parents states the intent for everything inside them. A connection
  that only may be `requires` makes D2 info. D3 has no finding where it can't be checked:
  nothing the source owns has imports read (pack code outside the source roots, an
  element with no code), or the target owns no code (an external system).
- **D10** as amended above. The search is over places, with one extra place per element
  that each of its places reaches and is reached from, possibly: that is the step through
  an element from one file to another.
- **An invariant's status** (`context_for_change`, `diff`'s invariants) counts D10 beside
  G10: an invariant the code breaks is violated.
- **On pernocta:** 27 D2 and 2 D3, no D10. The D2s are slices importing the kernel
  (`store`, `model`, `check`, `problems`, …) where the model declares only their
  `requires` on `core.api`, as ADR 0034 predicted. The D3s are two hand-lifted
  connections the code no longer has: `text` to `check` (for `Stats`, gone since `text`
  reads `pernocta.api`) and `core.api` to `views`.
