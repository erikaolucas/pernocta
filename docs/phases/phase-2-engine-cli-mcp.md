# Phase 2: Engine, CLI and MCP Server

**Duration:** about 2–2.5 months · **Team:** 2–4 · **Depends on:** Phase 1 exit ·
**Feeds:** Phase 3 (the GUI, [phase-3-gui.md](phase-3-gui.md)), Phase 4 (import assistant and forward workflow)

## Goal

Build a headless pernocta that any MCP-capable agent can use and that a person can drive
from the command line. It loads the model, indexes the code, links the two, reports
drift, exports diagrams, and connects an existing repo to its first integrations
through a guided flow. There is no GUI and no LLM inside the core (FOUNDING P6, P7).

## Architecture

```mermaid
flowchart LR
  subgraph Repo
    M[pernocta/ model files]
    C[source code]
  end
  subgraph Core[pernocta core · Python]
    L[Loader & validator]
    W[Format-preserving writer]
    X[Extractors<br/>Tree-sitter · SCIP]
    I[(Index · SQLite<br/>.cache/index.db)]
    K[Linker]
    D[Drift engine]
    E[Exporters<br/>Mermaid · SARIF · JSON]
    G[Integration runner]
  end
  M --> L --> I
  C --> X --> I
  I --> K --> D --> E
  W --> M
  CLI[pernocta CLI] --> Core
  MCP[MCP server] --> Core
  Agents[Claude Code · Cursor · …] --> MCP
  G --> CI[GitHub Actions] & AG[agent configs] & IDX[SCIP indexers]
```

### Components

**Loader and validator.** Parses requirements, structure and config against the
Phase 1 schemas and resolves every ID reference. Errors carry file and line positions.

**Format-preserving writer.** All writes, from the CLI or from MCP, produce minimal
diffs. Use a CST-preserving YAML library for front matter. Model files are written in one
canonical form ([ADR 0002](../decisions/0002-structure-format.md)), so minimal diffs follow
from determinism. (Originally: for LikeC4, if adopted,
edit through its language services.) An MCP write that reformats a whole file is a bug,
because it makes agent edits unreviewable.

**Extractors**, in two tiers (see FOUNDING P10):

- *Tree-sitter* (all languages, fast, incremental): files, top-level symbols, imports.
  Used for unmapped-code detection and for fast re-checks after small edits.
- *SCIP* (where indexers exist): fully resolved symbols, references and
  implementations. pernocta runs the indexers as external processes (`scip-typescript`,
  `scip-python`, `scip-java`, `scip-go`, `rust-analyzer scip`, …) at pinned versions,
  managed as integrations, and ingests `index.scip`.
- *Boundary extractors*: OpenAPI, protobuf and SQL DDL read as type sources, so that
  both sides of a cross-language boundary reference the same definitions.

**Index.** A SQLite database in `pernocta/.cache/index.db`, derived and rebuildable
(P3). Main tables: `files` (path, content hash), `symbols`, `occurrences`, `edges`
(caller → callee, importer → imported, implementer → interface), `elements`,
`requirements`, `links`, `findings`. Updates are incremental by content hash.
`pernocta index --rebuild` reproduces the index from scratch.

**Linker.** Resolves bindings to symbol sets, with more specific bindings winning. It
lifts symbol-level edges to element-level edges and computes derived states: bound,
planned, orphaned, unmapped.

**Drift engine.** Compares authored structure with extracted structure. Findings:

| Code | Finding | Default severity |
|---|---|---|
| D1 | **Dangling binding**: a bound symbol no longer exists. Suggest likely renames or moves | error |
| D2 | **Undeclared dependency**: extracted edges between elements A and B with no authored connection | warning |
| D3 | **Unsupported connection**: an authored connection with no extracted evidence and not marked `asserted` | warning |
| D4 | **Unmapped code**: symbols or files under no element, above a configurable size threshold | info |
| D5 | **Orphaned element**: bound, but no connections in or out | info |
| D6 | **Coverage gap**: an accepted requirement that no element satisfies, or a non-trivial element that satisfies nothing | info |
| D7 | **Broken reference**: a link to a missing requirement, element or document | error |

Severities are configurable per project. Planned elements never raise D1 or D3 (P9).

**Exporters.**

- *Mermaid* views: requirement tree, structure (C4-style flowchart), satisfaction trace
  (requirements ↔ elements), and element → code (element → files and symbols).
- *SARIF* for drift findings, so they appear in GitHub code scanning and in any
  SARIF-aware editor without extra work (P4).
- *JSON* for everything, for scripting.

**Integration runner.** Executes integration manifests (Phase 1) through
detect → propose → apply → verify → remove (P5).

## CLI

The command set is specified in [cli.md](../spec/cli.md) (2026-10-23); this table is its
phase-level summary. Integrations are `integration add|remove|list`, and `link` creates a
connection between ports, so that "connect" isn't used for both.

| Command | Purpose |
|---|---|
| `pernocta init` | A new, empty project; `init --guided` sets up an existing repo (see below) |
| `pernocta index [--rebuild]` | Build or update the index |
| `pernocta check [--scope <id>] [--format text\|json\|sarif]` | Drift report; non-zero exit on errors, for CI |
| `pernocta show <id>` | Any requirement, element or symbol, with its neighbourhood |
| `pernocta trace <id> [--up\|--down]` | Requirement → elements → code, or the reverse |
| `pernocta req new\|edit\|accept` | Requirement authoring |
| `pernocta element add\|edit\|move\|remove\|bind\|accept`, `port …`, `link <from> <to>`, `template use` | Structure authoring |
| `pernocta export mermaid <view> [--scope <id>]` | Diagram export |
| `pernocta integration add\|remove\|list <integration>` | Add, remove or list integrations |
| `pernocta doctor` | Health check of the model, index, indexers and every integration |
| `pernocta mcp` | Serve MCP over stdio |

## Guided integration in this phase

`pernocta init --guided` is the first impression for every existing repo, so it gets as
much care as the engine.

1. **Detect** languages (from manifests and extensions), installed indexers, existing
   docs (README, `docs/`, ADRs), boundary artifacts (OpenAPI, `.proto`, SQL), CI
   (GitHub Actions), and agent configuration (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`,
   `.cursor/`).
2. **Propose** a `pernocta.toml`, an empty or seeded model, and the integrations below.
   Show every file that would be written.
3. **Apply** after confirmation; `--dry-run` is the default in non-interactive mode.
4. **Verify** with `pernocta doctor`.
5. Leave **no edits to source code**. The minimum viable adoption is `pernocta.toml` plus
   one element bound to `**`.

Optional seeding from directory layout (one element per top-level package, bound by
glob) gives a coarse but valid model in seconds. Better modelling is Phase 4's
LLM-assisted import.

Integrations shipped in Phase 2:

| Integration | What it does |
|---|---|
| Language indexers | Detects, installs (or explains how to install) and pins SCIP indexers per language |
| MCP client registration | Registers `pernocta mcp` with Claude Code (`.mcp.json`), Cursor and VS Code, and offers a short snippet for `CLAUDE.md` or `AGENTS.md` explaining how to use the tools |
| GitHub Actions drift gate | Adds a workflow running `pernocta check --format sarif` and uploading results to code scanning |
| Pre-commit hook (optional) | Fast Tree-sitter-only check before commit |

Later phases add Jira, Linear, Agent Trace and others through the same runner, with no
special cases.

## MCP server

Keep the tool count small, because agents choose worse from long tool lists. The server
gives read and write access to requirements and structure. For code it gives read and
navigation access only: agents already have file-editing tools, and pernocta re-indexes
after they edit (P4).

**Tools**

| Tool | Purpose |
|---|---|
| `search` | Full-text and filtered search across all three layers |
| `get` | Any ID, with a configurable neighbourhood depth |
| `trace` | Up or down the layer links |
| `context_for_change` | For an element: its description, interfaces, linked requirements (as acceptance criteria), bound files, and the interfaces of its neighbours. This is the core of the forward workflow |
| `check` | Drift findings, optionally scoped to elements or files |
| `write_requirement` | Create or update; new items by agents default to `proposed` |
| `write_element` | Create or update elements, relations and bindings; same default |
| `export_diagram` | Mermaid for a view and scope |

**Resources:** `pernocta://requirement/{id}`, `pernocta://element/{id}`,
`pernocta://view/{name}`.

**Prompts:** `scope-change` (gather context, then edit code within one element) and
`review-drift` (walk through findings and propose fixes for a human to accept).

## Testing and measurement

- **Golden fixtures:** Phase 1's hand models of repos A–C, with snapshot tests of index
  contents, linker states and drift output.
- **History replay harness:** step through N commits of each test repo, run `pernocta
  check` at each commit, and record findings. This gives drift-noise numbers (how
  many findings per commit, and how many a person judges as false positives). It is the
  main instrument for the month-six gate, so build it in this phase, not later.
- **Agent evaluation:** a small task set per test repo (for example "add rate limiting
  to the session store"). Run an agent with and without the pernocta MCP server and
  compare success rate, files touched outside scope, and token use.
- **Dogfooding:** from week 6, pernocta models its own repository.

**Performance targets**

| Operation | Target |
|---|---|
| Initial index, 100k LOC | < 2 min (mostly SCIP indexer time) |
| Re-check after a one-file change | < 2 s (Tree-sitter path) |
| MCP read calls | < 200 ms p95 |

## Milestones

| Weeks | Milestone | Content |
|---|---|---|
| 1–3 | **M2.1 Model and index** | Loader, validator, writer, CLI skeleton, Tree-sitter extraction, SQLite index, `show` and `trace` |
| 3–6 | **M2.2 Linking and drift** | SCIP ingestion, boundary extractors, linker, drift engine D1–D7, SARIF and JSON output |
| 6–8 | **M2.3 MCP and export** | MCP server (tools, resources, prompts), Mermaid views, agent-evaluation tasks |
| 8–10 | **M2.4 Integration and measurement** | `init`, `connect`, `doctor`, the four integrations, history replay harness, dogfooding |

## Exit criteria

- On every test repo, `pernocta init` produces a working setup in under 10 minutes with no
  manual file edits, and `pernocta doctor` passes.
- Drift findings on all golden fixtures match expectations.
- The history replay harness reports a false-positive rate for D1–D3 that the team
  judges tolerable, with the threshold agreed in advance and recorded in an ADR.
- In the agent evaluation, agents using pernocta do at least as well as without it and
  touch fewer out-of-scope files.
- pernocta's own repository is modelled in pernocta, and its CI runs the drift gate.

## Out of scope

GUI (Phase 3); LLM-assisted import and requirement inference (Phase 4); provenance and
commit structuring; project-management sync; structure packs beyond the base kinds.

## Risks

| Risk | Mitigation |
|---|---|
| SCIP indexers are fragile across build setups | Tree-sitter-only mode is always available; the indexer integration reports clearly what is missing |
| Drift findings are noisy and get ignored | Measure with replay from week 8; tune defaults and severities before adding features |
| Format-preserving writes are harder than expected (now only for requirement Markdown; model files are canonical, ADR 0002) | Prototype the writer in M2.1, since it determines whether agent edits can be reviewed |
| MCP tool design doesn't match how agents work | Run the agent evaluation in M2.3, not at the end; iterate on the tool descriptions |
| Scope creep into the GUI | The CLI is the only view until Phase 3 (the Mermaid export is deprioritised: its subgraphs are trees, and containment is not, ADR 0017 §7) |
