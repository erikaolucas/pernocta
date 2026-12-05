# CLAUDE.md

## Project

**pernocta** (working name) is an LLM-assisted development tool that lets developers and
agents work on a codebase through three linked layers: **requirements** (intent),
**structure** (architecture elements and the connections between them), and **code**. Its first aim is to
nudge people and agents toward good long-term systems-engineering decisions by default;
vertical slices, in layers, are its first-class architecture
([ADR 0034](docs/decisions/0034-vertical-slices-cli-first.md)). The primary interface is a
git-like command line; the MCP server is the second, over the same API. Diagrams are
exported to LikeC4 ([ADR 0027](docs/decisions/0027-exported-diagrams-gui-paused.md)), and
are a low priority; a
local web app embedded by editors ([ADR 0007](docs/decisions/0007-browser-first-frontend.md))
is paused until the agent-facing work has usage behind it.

Status: core implementation, slice 1 done: the data model and TOML store; type expressions
and set domains; packs, registry and core vocabulary; kinds, templates, graded checks and
invariants (record-format revision 9); and the core API (version 0) with the `pernocta`
CLI: `init`, `check`, `show`, `format`, `pack lock`, `pack list`; see
[docs/design/core-architecture.md §6](docs/design/core-architecture.md#6-slice-1-in-five-steps).
Slice 2 is in progress: quakelog modelled forward with pernocta. Done: `lifecycle_status`
(ADR 0019), requirements (record-format §7, `pernocta req new`) and authoring (api.md
§4.9–§4.10: `element`, `port`, `link`, `unlink`, `invariant`, `template use`), reading
code with Tree-sitter (ADR 0020, `pernocta pack fetch`), and the Python pack
(`packs/python/`) with drift findings D1, D4, D8, D9, and `pernocta pack install`.
Phase 3's caching, change notifications and kinds in the API are done and kept; its GUI
(layout, scenes, UI server, web app) was built, then paused and deleted on 2026-11-10
(ADR 0027; last in commit `5f0910e`). Record-format revisions 13 to 15 are done: containment
is a tree, template instances are `T-` records, views keep no positions, and records have a
`description` (ADRs 0026, 0027, 0033). The MCP server is under way (ADR 0028): `pernocta mcp` serves the read tools
(`get`, `list`, `check`), the write tools (`create`, `update`, `remove`, `use_template`,
`new_requirement`), `context_for_change` (also `pernocta context`), the resources and change
notifications, the prompts `scope_change` and `review_drift`, and registration with
`pernocta init --mcp`, now `pernocta mcp register` (steps 1–6); and pernocta models itself in `pernocta/`, with the
server registered in `.mcp.json` (step 7). Done since: `pernocta check --stats` (ADR 0031
§2), the LikeC4 exporter (ADR 0027: `pernocta export likec4`), and ADR 0030's `requires`
kind, with pernocta's dependency graph lifted by hand. Then, in order (ADR 0034 §9,
accepted 2026-11-16): pernocta's slices modelled in two layers, interfaces and operations
(step 2, done); invariants over element kinds (step 3, done: `kind:<element kind>`,
record-format revision 17); the outer ring refactored into the
entry point, the API's registration and dispatch (done: `pernocta.api.operations`, api.md
§10, and every operation in a slice of
`pernocta.operations`, with its work, text, results and prompts, and its tests in `tests/operations/<slice>/`), the two interfaces and the operation slices (step 4, done); versions (ADR 0035, done: three semver versions, the format `0.17.0`,
written as `format` in every file and read exactly, the core API `0.1.0` and the pack API
`0.0.0`); `status`, `diff` and `log` (ADR 0029, step 5; done: the project at a git
revision, `Session.at` and `show <ref>@<rev>`; two states compared, all of ADR 0029 §2's
parts, `pernocta.api.compare` and `Session.state`, and coupling, `pernocta.metrics`, in
`check --stats`; `pernocta status`; `pernocta diff` and the MCP tool `diff`; `pernocta log`; Markdown and LikeC4 diffs to
come); ADR 0030's import edges and the measures of interconnectedness (step 6, done:
imports extracted for Python and the new TypeScript pack, `packs/typescript/`, format
0.18.0, pack API 0.1.0; lifted to elements, with D2, D3 and D10, an import an invariant
forbids, and `attrs.asserted` exempting a connection from D3; coupling, sibling edges and
undeclared edges over the declared and the extracted graph); next, step 7: the rest of
ADR 0030, ADR 0032, the replay harness and the agent evaluation; and, throughout, the friction log
and measurement ([docs/friction-log.md](docs/friction-log.md), ADR 0031).
ADRs 0036 (one glossary, and no code with two meanings), 0037 (templates for
architectures: repeated parts, closed parents, order, and seven primitives), 0038 (guided
`init` as graded, interactive pattern matching) and 0039 (APIs as types, and a parent's
ports as summaries of its children's) are accepted; 0037 to 0039 are not implemented yet,
and ADR 0039 §1 comes first.
Slice 2's plan and decisions are in
[core-architecture.md §6a](docs/design/core-architecture.md#6a-slice-2-plan-agreed-2026-10-26-revised-2026-10-27-in-progress).

Development: `uv sync`, then `uv run pytest`, `uv run pyright` (strict), `uv run ruff check`
and `uv run ruff format`; `uv run pernocta` runs the CLI. Tests are laid out by slice
(`tests/kernel/`, `api/`, `interfaces/<cli|mcp>/`, `operations/<slice>/`, `system/`), and
`uv run pytest -S check,cli` runs only the named slices' tests. After changing record
specifications, regenerate the schemas with
`uv run python -m pernocta.store.jsonschema docs/spec/schemas`. The API's result schema
is made from what is registered and not committed; `uv run python -m pernocta.api.schemas`
prints it.
At the end of every slice step or modelling session, add an entry to
[docs/friction-log.md](docs/friction-log.md) (ADR 0031).

## Read first

**[docs/FOUNDING.md](docs/FOUNDING.md) defines the project's principles. Follow it.**
If a request conflicts with a principle (for example, generating code wholesale from
structure, making a database the source of truth, rebuilding something an existing tool
already does, or adding an integration without the detect → propose → apply → verify →
remove flow), say so before proceeding. Principles change only through an ADR.

## Documents

- [docs/FOUNDING.md](docs/FOUNDING.md): purpose, the three layers, principles, non-goals
- [docs/glossary.md](docs/glossary.md): the terms, one meaning each, and every code
  (findings, principles, rules) in one place
- [docs/phases/phase-1-format-design.md](docs/phases/phase-1-format-design.md): file formats, ADRs, hand modelling
- [docs/phases/phase-2-engine-cli-mcp.md](docs/phases/phase-2-engine-cli-mcp.md): core engine, CLI, MCP server, guided integration
- [docs/phases/phase-3-gui.md](docs/phases/phase-3-gui.md): the GUI, paused by ADR 0027 and kept as history
- [docs/friction-log.md](docs/friction-log.md): dated entries on what using pernocta was like; the input to every new ADR (ADR 0031)
- [docs/TODO.md](docs/TODO.md): what the project owner wants to come back to, without a date
- [docs/test-repos.md](docs/test-repos.md): how test repositories are chosen and used
- `docs/decisions/`: ADRs, named `NNNN-short-title.md`
- `docs/spec/`: format specification and JSON Schemas (Phase 1 output):
  [structure-format.md](docs/spec/structure-format.md) (the structure model: elements, ports,
  connections, templates), [partial-knowledge.md](docs/spec/partial-knowledge.md) (set semantics, P14)
  [types.md](docs/spec/types.md) (type expressions, what connections carry) and
  [record-format.md](docs/spec/record-format.md) (the file formats, version 0.18.0: model records,
  bindings, requirements, `pernocta.toml`, packs, integration manifests) and
  [pack-api.md](docs/spec/pack-api.md) (how pack code implements domains) and
  [api.md](docs/spec/api.md) (the core API every frontend uses; version 0.1.0 until the first
  release) and [cli.md](docs/spec/cli.md) (the `pernocta` command line)
- [docs/design/core-architecture.md](docs/design/core-architecture.md): preparation for the
  Python core
- [docs/design/architecture-patterns.md](docs/design/architecture-patterns.md): 61 common
  architectures evaluated as templates, and composed from seven primitives (the research
  behind ADRs 0037 and 0038)
- `portfolio/`: test projects (`mtbf` extracted from an existing repo; `quakelog` built
  forward)

## Conventions

- Use terms as [docs/glossary.md](docs/glossary.md) defines them, and add a term or code
  there in the change that introduces it; no code ever has two meanings (ADR 0036). A bare
  code is a finding (`D10`); a rule is cited by its own prefix (`PK3`, `SF3`) or, where a
  finding shares the prefix, with its document (`structure-format RL2`). Say what a code
  means where it is cited. An edge between elements is a connection, never a relation.
- Record significant decisions as ADRs before or alongside implementation.
- The core engine is deterministic: no LLM calls in parsing, indexing, linking, drift
  detection or export.
- Writes to model files must preserve formatting and produce minimal diffs.
- The core is written in Python ([ADR 0006](docs/decisions/0006-engine-language-python.md))
  and knows no modelled language, data format, protocol or version scheme: those come
  from packs ([ADR 0009](docs/decisions/0009-core-is-format-agnostic.md)).
- Packs are versioned directories of pernocta TOML (kinds, templates, types, domains,
  icons), with optional pure-Python code that only implements the domains their data
  declares. They live in one user-global directory; `pernocta.toml` lists them with semver
  ranges, and the committed `pernocta/packs.lock` pins them
  ([ADR 0014](docs/decisions/0014-packs.md)). "Plugin" is retired as a term.
- Declarations denote sets (P14, [ADR 0008](docs/decisions/0008-declarations-denote-sets.md)):
  defaults are non-restrictive and checks are graded, not pass/fail.
- Structure files are written by pernocta in one canonical, fully explicit form; there is
  no shorthand ([ADR 0010](docs/decisions/0010-tool-written-model-files.md)). The format is
  pernocta's own TOML records, one file per record type, sorted by ID
  ([ADR 0002](docs/decisions/0002-structure-format.md)); LikeC4 is not used.
- Three versions, all semver ([ADR 0035](docs/decisions/0035-versions.md)): the format
  (`0.18.0`), the core API (`0.1.0`) and the pack API (`0.1.0`). Every file in pernocta's
  format says its `format`, and only that exact version is read: no compatibility between
  versions yet. Any change to the format raises its minor version, with a migration script
  in `tools/`.
- Files in the repo are the source of truth; SQLite is a disposable working store, and
  provenance lives in git commit trailers ([ADR 0001](docs/decisions/0001-source-of-truth.md)).
- IDs are `E-`/`P-`/`C-`/`R-`/`V-`/`I-` (invariant)/`T-` (template instance) plus 8 Crockford base32 characters
  ([ADR 0003](docs/decisions/0003-ids.md)). Bindings are `path:<glob>` or
  `<domain>:<symbol>`, with a pack domain that declares the `binding` capability ([ADR 0004](docs/decisions/0004-bindings.md)). Everything
  lives under `pernocta/` ([ADR 0005](docs/decisions/0005-directory-layout.md)).
- Connections carry types; boundary artifacts are type sources that types reference, not
  elements ([ADR 0011](docs/decisions/0011-type-sources.md)). Registry names put the owner
  first (`python.call`).
- Ports are one-way and single-typed; parents wrap their children, expose their ports and
  don't bind to code ([ADR 0013](docs/decisions/0013-ports-parents-isolation.md)).
  Containment is a tree: one `parent` per element ([ADR 0026](docs/decisions/0026-tree-model-and-instance-records.md)).
- Kinds form one restricted type system: names in hierarchies (`refines`, `includes`),
  values as intervals of sets. Elements, ports and connections have `kinds`, each connection kind a
  graph; an output's `affected_by.<kind>` lists exactly the inputs a path of that kind comes
  through (absent: unknown; in templates, an upper bound, [ADR 0018](docs/decisions/0018-affected-by-lists-are-exact.md)); invariants (`no_path`, `no_cycle`) are properties of paths in one kind's graph
  ([ADR 0015](docs/decisions/0015-kinds-graphs-invariants.md)).
- Connections describe themselves: each has its own `kinds` and payload `type`
  ([ADR 0016](docs/decisions/0016-connections-describe-themselves.md)).
- Templates replace protocols ([ADR 0017](docs/decisions/0017-templates.md)): ordinary
  elements, ports, connections and invariants in a template context (a pack's
  `templates/`, or `pernocta/templates/`), one directory per template. An instance is a
  `T-` record, not an element; a record follows a template through
  `templates = [{ of = "<owner>:<ID>", instance = "T-…" }]`, the instance naming its
  template as `<owner>:<name>` ([ADR 0026](docs/decisions/0026-tree-model-and-instance-records.md)), and conforms when each of its
  intervals lies within its template's. Kinds within a bound use closed-world inclusion:
  `must` is the meaning a thing has at least, `may` at most.
- The core connection kinds are `trigger`, `data` and `requires` (a static dependency, for
  which imports are the evidence; [ADR 0030](docs/decisions/0030-two-languages-import-edges-ci-gate.md)).
  A new sort of relation between elements is a connection kind, with its own graph, not a
  record type of its own.
- Pernocta focuses on two languages, Python and TypeScript, while the core stays
  language-agnostic (ADR 0030).
- Vertical slices, in layers (ADR 0034): a layer is a parent whose children are slices,
  crossed only through its API; siblings never require siblings; slices register
  themselves, so adding or removing a feature changes no other file and no list of
  features exists. pernocta's layers are interfaces (CLI, MCP) and operations.
- Attributes first: a new property in its early stages is an attribute (`attrs.<key>`,
  declared by a kind); promoting it to a field of its own settles its behaviour. `external`
  (an element standing for something outside the system) is one, read by `check --stats`.
- Measure before adding: every feature ADR says what it measures, and no new semantics
  without a friction-log entry that asks for it; a model's ceremony budget is 3 to 15
  records per thousand lines of bound code ([ADR 0031](docs/decisions/0031-measurement-before-features.md)).
- Prefer adopting existing standards and tools (MCP, Tree-sitter, SCIP, LikeC4, Mermaid,
  SARIF, Agent Trace, SPDX) over building new ones.

<!-- pernocta:begin (written by `pernocta mcp register`) -->
## pernocta

This repository's intended structure is modelled with pernocta, in `pernocta/`: elements,
their ports and the connections between them, invariants, and the requirements each element
satisfies, bound to the code. The `pernocta` MCP server serves it.

- Before changing code, call `context_for_change` on the element the code belongs to, or on
  the requirement the change serves: it links the requirements, states the invariants, and
  lists the ports and neighbours the change must keep working.
- After changing code or structure, call `check`, and fix or explain the findings the change
  added.
- Change files under `pernocta/model/` and `pernocta/templates/` only through the tools
  (`create`, `update`, `remove`, `use_template`). Requirement files in
  `pernocta/requirements/` are Markdown, edited by hand.
- Give elements you add a `lifecycle_status`: `implementation` for code that exists,
  `proposed` for an element you suggest, for a person to accept.
<!-- pernocta:end -->
