# pernocta core: architecture (preparation)

> **Status: draft 1 (2026-10-13).** Preparation for writing the core in Python
> ([ADR 0006](../decisions/0006-engine-language-python.md)). Nothing is implemented. The
> storage design, IDs, bindings and layout are settled (ADRs 0001–0005).

## 1. Constraints

| Source | Constraint on the core |
|---|---|
| P1, P2 | Code is never generated from structure. Disagreement is reported, never silently reconciled. Derived facts are never written back as if authored |
| P3 | Plain-text files in the repo are the source of truth. The index is a disposable cache |
| P6 | Everything the CLI or GUI can do goes through one core API, also exposed over MCP |
| P7 | Deterministic: no LLM, no network, no wall-clock in parsing, indexing, linking, checking or export. Stable ordering everywhere |
| P10, [ADR 0009](../decisions/0009-core-is-format-agnostic.md), [ADR 0011](../decisions/0011-type-sources.md) | No built-in language, data format, protocol, type-source format or version scheme. All come from packs ([ADR 0014](../decisions/0014-packs.md)) |
| P11 | Element kinds and building blocks come from a registry that packs extend |
| P14, [ADR 0008](../decisions/0008-declarations-denote-sets.md) | Declarations are sets: defaults are ⊤, checks are graded, domains come from packs |
| [ADR 0010](../decisions/0010-tool-written-model-files.md) | pernocta writes structure files itself, in one canonical, fully explicit form |
| [ADR 0007](../decisions/0007-browser-first-frontend.md) (proposed) | Thin clients: layout and state live in the core; the GUI talks a UI protocol |

## 2. The structure source of truth (resolved)

Decided by [ADR 0001](../decisions/0001-source-of-truth.md) and
[ADR 0002](../decisions/0002-structure-format.md):

- **Text files in the repo are the source of truth**; SQLite in `pernocta/.cache/` is the
  working store.
  - Every write goes core API → validate → SQLite transaction → rewrite the affected model
    files canonically.
  - Changed files (after checkout, merge and so on) are detected by hash and re-imported;
    the files win.
- **Format: pernocta's own TOML records.**
  - Records are flat and reference each other by ID; containment is a `parents` field.
  - One file per record type (`elements`, `ports`, `connections`, `views`, `invariants`,
    `kinds`, `types`), sorted by key, in one canonical form, read with `tomllib` and written
    by our own emitter. Templates use the same files in a `templates/` directory.
  - JSON Schemas generated from the data model validate the parsed records.
- **Provenance comes from git commit trailers**, produced from a change journal by a
  `prepare-commit-msg` hook.
- **A record-level git merge driver** ships as an integration.
- **LikeC4 is dropped.** Diagrams come from the browser GUI and a Mermaid exporter.

## 3. Repository and package layout

The core is one distribution. First-party packs live beside it in the pernocta repository
as pack directories, written against the same pack format and pack API third parties use
([ADR 0014](../decisions/0014-packs.md)). Packs are used from the user-global packs
directory; how they get there is deferred.

```
pyproject.toml                   # the core distribution
src/pernocta/
  model/        # Element, Port, Connection, IDs, kinds: pure data, no I/O. Elements hold
                #   parent and children links in memory, though files store only `parent`
  types/        # type expressions: parsing, canonical text, three-valued subtyping (types.md)
  sets/         # Domain protocol, generic finite-poset and interval domains, grades, propagation
  vocabulary.py # the core vocabulary (ADR 0013 §6)
  semver.py     # pernocta's own semver, for pack versions (ADR 0014 §10)
  project.py    # a whole project: model, packs, registry and findings
  store/        # model and pack files: TOML load, validation, canonical emitter, shards,
                #   pack manifests, icons (§2)
  registry/     # the assembled vocabulary: core, packs and project; resolution and the lock
  journal/      # change journal → commit trailers (provenance, ADR 0001)
  requirements/ # Markdown requirements: front matter, link resolution, reverse-link blocks
  index/        # SQLite cache (derived, rebuildable)
  link/         # bindings → code, most-specific-wins, derived states (planned, unmapped, …)
  check/        # findings: D1–D8, F*, graded set checks
  api/          # the one core API used by cli/ and mcp/ (api.md)
  cli/          # `pernocta …`
  mcp/          # MCP server (official Python SDK)
packs/
  # Topic packs, one idea each (ADR 0013), for example:
  #   messaging/   request, response, event, error; message and stream templates
  #   deps/        build, test and development requirements
  #   patterns/    MVC, client-server, layered
  #   concurrency/ queues, locks, threads
  mermaid/      # exporter: views → Mermaid (renders on GitHub/GitLab without tools, P13)
  git/          # integration: record-level merge driver, prepare-commit-msg trailer hook
  python/       # call and import templates; python.type and python.symbol
                #   domains; the python binding; PEP 440 versions. Its Tree-sitter adapter
                #   waits for the ADR on dependencies of pack code
  json/         # JSON payload domain (a JSON Schema subset)
  http/         # exchange templates; OpenAPI type sources
  sql/          # client and server templates; DDL type sources
tests/
  packs/testkit/<version>/  # synthetic kinds, templates and domains for testing the core
```

## 4. Core abstractions (sketch)

These sketches show shape and naming, not final APIs.

```python
class Answer(Enum):                      # three-valued logic
    YES = "yes"; NO = "no"; UNKNOWN = "unknown"

class Domain(Protocol[T]):               # P14: every set-valued attribute lives in a domain
    id: str
    def top(self) -> T: ...
    def bottom(self) -> T: ...
    def meet(self, a: T, b: T) -> T: ...
    def join(self, a: T, b: T) -> T: ...
    def leq(self, a: T, b: T) -> Answer: ...
    def is_empty(self, a: T) -> Answer: ...
    def witness(self, a: T, b: T) -> object | None: ...   # a member of a not in b
    def parse(self, text: str) -> T: ...                   # canonical text form
    def render(self, a: T) -> str: ...

@dataclass(frozen=True)
class Interval(Generic[T]):              # [must, may]; exact when must == may
    domain: str
    must: T
    may: T

class Grade(Enum):
    SAFE = "safe"; POSSIBLE = "possible-mismatch"; KNOWN = "known-mismatch"; IMPOSSIBLE = "impossible"
```

A pack's contents, and how each part is provided:

| Part | Declared in | Provided by |
|---|---|---|
| Element kinds, with icons and attribute declarations | `kinds.toml` | data |
| Templates: elements, ports, connections and invariants that others follow (ADR 0017) | `templates/*.toml` | data |
| Named types: abstract types and aliases | `types.toml` | data |
| Set domains | `domains.toml`, capability `set` | code: the `Domain` interface above |
| Version schemes | capability `version_scheme` | code: `parse(str) → key`, a total order, range syntax. The core wraps it in an interval domain |
| Type sources | capability `type_source` | code: read `<domain>:@<path>#<fragment>` from a file into a type in that domain |
| Bindings | capability `binding` | code, per [ADR 0004](../decisions/0004-bindings.md): list definitions in a file; build canonical symbol names; check existence (three-valued); answer "is A inside B?"; suggest renames; module-level imports. Later: SCIP or language-server semantics |
| Integrations | `integrations/*.toml` | data (record-format §9.4) |
| Exporters; verification hooks on kinds | later, each with a declaring record | code |

Pack code is loaded from the pack's `code/` directory and registers implementations, through
a registrar, only for what its data declares (ADR 0014 §4, §7). Its contract, the public
`pernocta.packapi` and the checks in `pernocta.packapi.testing` are in
[pack-api.md](../spec/pack-api.md).

**Where the meaning of attributes lives.** In the kind that declares them: each
`attrs.<key>` declaration gives the attribute a type expression and an optional default
(record-format §3.6). Checks that data can't express, such as a `mutex` kind's capacity
rule or a check that bound code actually takes the lock, are pack code, once verification
hooks have a declaring record. The core validates `attrs.*` against the declarations and
attaches no meaning of its own. Project kinds have only the data part.

Rules for the core:

- **No technology names in core code.** A grep for `json`, `http` or `python` under
  `src/pernocta/` should find only pernocta's own needs (for example reading
  `pernocta.toml`), never modelled-system knowledge.
- **Pure functions over immutable model snapshots.** I/O lives only in `store/`,
  `index/` and pack code.
- **Deterministic ordering.** Everything is sorted by ID before iterating, emitting or
  reporting.

## 5. Dependencies

| Need | Choice | In the core? |
|---|---|---|
| Read own files | `tomllib` (stdlib) | yes |
| Write own files | Our own canonical TOML emitter (small; guarantees byte-stable output) | yes |
| Schemas | JSON Schema generated from the record dataclasses; validated with `jsonschema` | yes |
| Requirement front matter | `ruamel.yaml` (round-trip, keeps formatting; users edit requirements by hand) | yes |
| Index | `sqlite3` (stdlib) | yes |
| MCP | the official `mcp` Python SDK | yes |
| CLI | Click: one small pure-Python dependency, fast to start (the git hooks run it), explicit decorators that type-check under strict pyright, and `CliRunner` for tests. Typer is Click underneath, so moving later stays cheap (project owner, 2026-10-22) | yes |
| Icons | `defusedxml` (parses SVG without DTDs or entity expansion) | yes |
| Packs directory | `platformdirs` | yes (step 3f) |
| Pack resolution | `resolvelib`, the resolver pip uses | yes (step 3f) |
| Tree-sitter | `tree-sitter` (py-tree-sitter) and `tree-sitter-language-pack`, pinned to one version: a pack's queries depend on its grammar's node types. Grammars are fetched by `pernocta pack fetch` only; tests use the `tree-sitter-python` wheel, never the network ([ADR 0020](../decisions/0020-reading-code.md)) | yes (slice 2, step 3) |
| SCIP | protobuf bindings, or `scip print --json` | yes, with the code index (slice 3) |
| Dev | uv, pytest, hypothesis (property tests for the lattice laws), pyright (strict), ruff | dev only |

Minimum Python: 3.12.

## 6. Slice 1, in five steps

Goal: `pernocta check` produces graded findings on a hand-made model, with only the
the testkit pack. The first fixture is the spec's example project
([`docs/spec/examples/records/pernocta/`](../spec/examples/records/pernocta/)).

| Step | Content | Status |
|---|---|---|
| **1. Data model and TOML store** | Records, IDs, names; the model snapshot with parent and children navigation; the canonical emitter (C1–C11); the loader with errors and findings (D7 broken reference, S1 non-canonical, S2 parent cycle, S3 duplicate name, S4 stray view position); shards; write-only-what-changed saves; JSON Schemas generated into `docs/spec/schemas/v1/` | **Done** (2026-10-15). `src/pernocta/model/`, `src/pernocta/store/`; 53 tests, including a property test of emit → load → emit and byte-identical round trips of the example |
| **2. Type expressions and set domains** | Three-valued verdicts with reasons; the domain interface; the generic finite-poset and range domains; intervals `[must, may]`, `unify` and the four grades; the type-expression parser, canonical text, named types, and sound three-valued subtyping and emptiness | **Done** (2026-10-15). `src/pernocta/sets/`, `src/pernocta/types/`; 51 tests, including lattice laws, range sets against brute-force membership, and engine soundness against an explicit model of values |
| **3. Packs, registry and core vocabulary** | See the plan below | **Done** (2026-10-20). `src/pernocta/vocabulary.py`, `semver.py`, `project.py`, `packapi/`, `registry/`, and pack loading in `store/`; 133 new tests across 3a–3h (237 in all) |
| **4. Kinds, graded checks and invariants** | See the plan below ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md), [ADR 0016](../decisions/0016-connections-describe-themselves.md), [ADR 0017](../decisions/0017-templates.md), [ADR 0018](../decisions/0018-affected-by-lists-are-exact.md)) | **Done** (2026-10-22): 4a–4g; 293 tests in all |
| **5. CLI** | The core API, version 0 ([api.md](../spec/api.md)): sessions, references, `init`, `check`, `get`, `list`, `format`, `lock`, `packs`, results with `"api": 0`, errors; then the CLI over it ([cli.md](../spec/cli.md)): `init`, `check`, `show`, `format`, `pack lock`, `pack list`, on Click | **Done** (2026-10-23): `src/pernocta/api/` (sessions, references, the operations, results with `"api": 0`, errors) and `src/pernocta/cli/` on Click, installed as `pernocta`; `tests/test_api.py` and `tests/test_cli.py`. Slice 1 is complete |

### Step 3 plan

Inputs:
- [ADR 0013](../decisions/0013-ports-parents-isolation.md): connection kinds as a field;
  one-way, single-typed ports with `affected_by`; parents as wrappers with derived ports;
  isolation; a minimal vocabulary
- [ADR 0009](../decisions/0009-core-is-format-agnostic.md): everything technology-specific
  comes from outside the core
- [ADR 0014](../decisions/0014-packs.md): packs, data first with optional code, replacing
  the entry-point plugins first planned here
- types.md T-8: owner-first names

| Part | Content |
|---|---|
| **3a. Model revision** | record-format revision 3: ports get `direction`, `kind`, one `type` and `affected_by`; connections and protocol messages get `kind`; protocol `refines` becomes optional; the `isolation` record and the `I-` prefix. New findings S5 (wrong direction), S6 (parent with bindings), S7 (undelegated parent port), S8 (malformed `affected_by`), S9 (a list on a parent's own port, added by the ADR 0013 amendment). Regenerate the schemas; rewrite the example project to match. **Done** (2026-10-16): 109 tests, adding the new findings, isolation round trips, `affected_by = []` versus absent, and a check that record-format §4's excerpts are verbatim from the example |
| **3b. Derived structure** | On the model snapshot: which ancestors expose each port (the lowest-common-ancestor rule, record-format §3.9); each element's exposed ports; a parent's composed input-to-output relation. These are pure functions of the records, used by views, checks and isolation. **Done** (2026-10-16): `Model.descendants`, `common_ancestor`, `exposed_by`, `boundary` and `affects`, derived lazily on the snapshot; 8 tests, including regrouping and the example's composed relation |
| **3c. Core vocabulary** | Defined in code, not by a pack: the types `any` and `nothing`; the kinds `trigger`, `data` and `unknown`; the element kind `unit`; the virtual input `unmodelled`. Nothing else. **Done** (2026-10-16): `src/pernocta/vocabulary.py` holds the names, the kind types, `RESERVED_OWNERS` (core names, `custom`, `path`: no pack may take these IDs), and the kinds' meaning, three-valued: `kinds_fit` and `causes` (trigger-graph membership). Records, record specs and the type parser take their names and defaults from it; `sets` no longer imports `model` at runtime. 6 tests |
| **3d. Pack format** | Per [ADR 0014](../decisions/0014-packs.md): the `pack.toml` manifest; the `domain` record (packs only); `kind` gains `icon`, `description` and attribute declarations; `[packs]` and `[pack.<id>]` in `pernocta.toml`. A pack directory loads through the project's loader and record specs, read-only. The SVG allowlist check. record-format and the JSON Schemas updated. **Done** (2026-10-17): `store/manifest.py`, `store/packs.py` (`load_pack`), `store/svg.py`, `store/icons.py`; ownership is checked per file against its owner (`custom` or the pack ID), replacing the `custom.` prefix rule; `domains.toml` is refused in projects; K1 for icons; `pack.schema.json`; the `tests/packs/testkit/0.1.0/` fixture, data only for now. 38 new tests (162 in all) |
| **3e. Registry** | One read-only registry from the core vocabulary, the resolved packs in dependency order, and the project's `kinds.toml`, `protocols.toml` and `types.toml` as the owner `custom`. Every name keeps its origin (pack, version, file, line). Checks: names in their owner's namespace; reserved pack IDs; names used only from required packs; `refines` acyclic and within its category. Clashes are findings, and the result doesn't depend on order. The registry is the type engine's `Environment`, and provides the kind poset and the protocol hierarchy. **Done** (2026-10-17): `src/pernocta/registry/` with `assemble(project, packs)`, entries with their origins, `is_kind` and `is_protocol` (three-valued), and the findings D7 and K2–K6. Type expressions and interval bounds are now checked when files load; `DomainRef` carries its owner, so pack paths resolve against the pack. A second fixture pack, `tests/packs/testkit_more/`. 12 new tests (174 in all) |
| **3f. Resolution and lock** | The packs directory (platformdirs, `PERNOCTA_PACKS_DIR`, or a parameter); pernocta's own semver versions and ranges; resolution with resolvelib, newest first; `pernocta/packs.lock` with versions and content hashes, used by checks and refreshed only on request; the resolution findings of ADR 0014 §9. A listed pack that isn't installed makes everything it would provide *unknown* (P14). **Done** (2026-10-18): `src/pernocta/semver.py`; `registry/directory.py` (the packs directory and an index of manifests), `resolve.py` (resolvelib), `lock.py` and `selection.py` (lock or fresh resolution); `src/pernocta/project.py` with `load_project` and `lock_packs`. Findings K7–K10. Decided: a locked version that isn't installed makes its pack unavailable; a hash mismatch uses the installed pack with an error; a missing or stale lock is a warning, and versions are resolved afresh; npm's pre-release rule; unusable pack directories are reported only for packs the project needs. 39 new tests (213 in all) |
| **3g. Pack code** | Loading `[code]` in-process as `pernocta_packs.<id>`; the registrar; implementations only for declared domains and capabilities; a missing or failing implementation makes values *unknown* **Done** (2026-10-20): `registry/code.py` (import policy, loading as `pernocta_packs.<id>_<hash>`, the registrar, guarded domains), the public `pernocta.packapi` with `[code] api = 1`, and `pernocta.packapi.testing` (pack, domain-law and version-scheme checks for pack authors); the registry's environment and protocol version ranges use the implementations; type-source paths must stay inside their owner; findings K11 and K12; testkit gains code; [pack-api.md](../spec/pack-api.md). Decided: a static import policy (standard library without networking, processes, native code or dynamic imports, plus `pernocta.packapi`); `version_scheme` counts as `set`; `binding` implementations wait for slice 2. 21 new tests (234 in all) |
| **3h. Test pack and tests** | `tests/packs/testkit/<version>/`, with code: a toy domain and a dotted version scheme, protocols with trigger and data messages (including a request/response pair), kinds with an icon, abstract types. Further fixture packs for conflicts and broken packs. Tests: namespace enforcement, clashes, missing packs and implementations becoming unknown, resolution and the lock, project contributions merging, deterministic order, SVG checks, and the types.md §6 import example end to end through the assembled registry | **Done** (2026-10-20): most of these landed with 3b–3g; 3h added the types.md §6 import example end to end (records written by the store, testkit installed and locked, checked and graded through the assembled registry), testkit's `testkit.symbol` domain and `testkit.import@1` protocol, and a test for a chosen pack that fails to load. It surfaced an open question on absent port types (types.md §7 Q2). 3 new tests (237 in all), 95% line coverage |

Topic packs and language packs come in slice 2 onwards.

### Step 4 plan

| Part | Content |
|---|---|
| **4a. Record-format revision 5** | ADR 0015's format and model: `kinds` (intervals of name sets) on ports, connections and messages; `affected_by.<kind>`; set-valued `refines` on kinds and types; `applies_to` and `includes` on kinds; `role_kinds.<role>` on protocols; `invariant` replacing `isolation`; `[conventions.kinds]`. One `Hierarchy` behind the type engine, `FinitePoset` and the registry; the registry's checks per sort; the derived relation per kind. Example project, packs, spec snippets and schemas rewritten. **Done** (2026-10-21): `sets/hierarchy.py` (one `Hierarchy`, with names known apart from listed parents, so an included kind from a missing pack keeps its edge); `NameSet` and its codec; per-kind `affected_by` and `Model.affects(element, kind)`; `Invariant`; the registry's hierarchies per sort and its checks for every place a kind is named; `[conventions.kinds]`; record-format revision 5; the example project adopts `trigger = ["data"]`, and structure-format's example F gains its `only-via` invariant. Tests reworked for revision 5, plus `tests/test_kinds.py` for hierarchies and sort checks; 243 in all |
| **4b. Kind checks** | The generic name-set domain (ADR 0015 §2); a connection's kinds within its ports' and including its messages'; `role_kinds`; conventions; `affected_by` lists for kinds a port can't carry; inherited attribute declarations (§8). Graded findings. **Done** (2026-10-21): `sets/names.py` (`NameSets`, the generic domain: up-closed sets of names, closed world, unknown where a name's parents are hidden); the registry's kind domain per sort, inherited `attributes()` and `icon()`; `src/pernocta/check/kinds.py` with G1–G4 and S8 for lists, run by `load_project`; K14 for conflicting inherited defaults. 9 new tests (252 in all) |
| **4c. Record-format revision 6 and flow checks** | ADR 0016 first: connections gain `type` and `message` (required with `protocol`) and lose `carries.<message>`; protocols list `roles` and `messages` by name, with `role.<r> = { kinds }` and `message.<m> = { from, to, kinds, type }`; `sync` goes. **Revision 6 done** (2026-10-22): records, specs and codecs; D7 for a message the protocol lacks; the registry's checks over `role.<r>` and `message.<m>`; G2 reads `message.<m>.kinds`; the example project, test packs, spec snippets and schemas rewritten. The protocol-based flow checks planned here are dropped: ADR 0017 replaces protocols with templates (4d, 4e) |
| **4d. Record-format revisions 7 and 8** | **Revision 7 done** (2026-10-22), ADR 0017's parts that don't concern templates: element `parents` (a set: containment is a directed acyclic graph, with exposure, paths, S2 and S3 reworked) and `kinds` (an interval of element kinds); `NameSets.within`, three-valued containment of kind intervals (ADR 0017 §4: closed-world inclusion, after a rule admitting specialisations was tried and dropped), used by G1 and G3 and checked against its definition, for reflexivity and for transitivity in `tests/test_kind_fit.py`. **Revision 8 done** (2026-10-22): template contexts in packs (`templates/`) and projects (`pernocta/templates/`), referenced as `<owner>:<ID>`; `templates = [{ of, root }]` on elements, ports, connections and invariants; protocols, protocol values and the protocol sort removed, with port `protocol` and `role` and connection `protocol` and `message`. Loading checks entries (only elements are instance roots; template elements don't bind; IDs shared between a project's model and templates are refused) and reports only definite errors inside templates; the mapping and conformance are 4e's. The example project's in-process calls and USGS exchange become project templates with four instance elements, and its SQL, import and CLI connections plain connections; testkit's protocols become templates; spec snippets (now with `# templates/` sections) and schemas rewritten; `tests/test_templates_store.py`. The one flow check that never depended on protocols (a connection's type against its ports') moves to 4e |
| **4e. Conformance and flow checks** | The mapping: images grouped by root and template record, missing (warning), duplicate or misplaced (error), template cycles (error). Conformance graded as in partial-knowledge §5, as interval containment: kinds, types, `affected_by` relations (with the template's `unmodelled` admitting unmapped inputs), invariant copies at least as strong. Template contexts report definite errors only. A connection's type within its producing port's and graded against its consuming port's. **Done** (2026-10-22): `src/pernocta/check/templates.py`, run by `load_project`, with M1–M3, G5–G8 and G9 (record-format §6); `contained` in `sets/bounds.py` for interval containment; the example project's instances conform, its types and flows being possible mismatches while its packs are absent. `tests/test_template_checks.py` covers each finding on instances of testkit's call template |
| **4f. Invariants** | Kind graphs over ports, through elements' per-kind lists; `no_path` (with `unless_through`) and `no_cycle`, three-valued. **Done** (2026-10-22): `src/pernocta/check/invariants.py`, run by `load_project`, finding G10. ADR 0018 (accepted the same day) makes written lists exact in the model and absent ones unknown, so a path of definite connections and written list entries is a violation (error), and any other path a possible one (warning); `Model.affects_bounds` composes parents' relations with a definite and a possible part, and G7 is an error for a written list. Checked in the model and, for violations only, in template contexts. `tests/test_invariants.py`, including structure-format's example F, which holds, and fails with a connection that bypasses the vault |
| **4g. Wiring and tests** | All checks in `load_project`; findings in the spec; the example project and quakelog-shaped fixtures end to end. **Done** (2026-10-22): `load_project` runs the store's integrity, icon and canonical-form checks, the registry's name checks, and the kind, template and invariant checks; `tests/test_finding_codes.py` keeps the codes the core can report equal to record-format §6's. `tests/packs/quakelog/` holds data-only stand-ins for the example's packs (c4, sql, python, messaging, json, semver, pep440, git, mermaid), so `tests/test_end_to_end.py` runs the example with its names resolved: no errors, only possible mismatches and unknown domain values; and five quakelog-shaped mistakes are each found (a container as the USGS server, an incomplete call instance, the database driving the CLI, a call that doesn't trigger). The end-to-end run also improved the type engine: absorption in unions and intersections, and a member lies within its union before anything is expanded |



#### Decisions for step 3

Resolved on 2026-10-16:
- the effect notation and joins: not adopted; kinds are a field, and inputs and outputs
  are related by `affected_by`
- which way `depends` reads: the kinds are now `trigger` and `data`
- when isolation is implemented: slice 1, step 4
- pairing a request with its response: not in the plan; perhaps a later feature
- the example project takes its element kinds from packs: `c4.software_system`,
  `c4.person`, `c4.component` from a `c4` topic pack after the C4 model, plus
  `sql.database` and `python.distribution`; abstract message types from `messaging`
- severities for packs: a listed or required pack that isn't available is an error (K2),
  once per listing; a project using a name from a pack it doesn't list is an error, and a
  pack using one it doesn't require is a warning (K3)
- a port owned directly by a parent may list `affected_by`, as a warning (S9), so that a
  partly delegated parent keeps what is known about it (ADR 0013, amendment). Without a
  list it is a black box in the composed relation
- base element kinds (`system`, `component`, `actor`, `external`, `store`, …) are spread
  across the topic packs rather than gathered in one. That makes the packs harder to
  write, but it should surface the difficulties pack authors will face, early

Moved to slice 2:
- the SQLite working store, with its write-through and change journal (ADR 0001)
- requirement files and their reverse links
- the Mermaid exporter
- the Python and JSON packs, run against quakelog

(Revised in the slice 2 plan below: SQLite, the JSON pack and the Mermaid exporter wait
for slice 3.)

## 6a. Slice 2 plan (agreed 2026-10-26, revised 2026-10-27, in progress)

**Goal: quakelog is modelled forward with pernocta.** Its requirements and structure are
written through pernocta, its elements are bound to its code, and `pernocta check`
reports drift between them. It is the first real measure of P12: whether the model is
cheaper to keep current than the documentation it replaces. quakelog's plan
([`portfolio/quakelog/PLAN.md`](../../portfolio/quakelog/PLAN.md)) gives the milestones:
M0 (model first, code-free), M1 (bind elements as code appears), with a friction log.

### Steps

| Step | Content |
|---|---|
| **0. Decisions first** (done: ADRs 0019 and 0020, accepted 2026-10-27; `lifecycle_status` implemented, record-format revision 10) | An ADR for `lifecycle_status` (below), and one for reading code: the core owns Tree-sitter and SCIP support, and how bindings are found, validated and checked for drift (below). Both before the steps that need them |
| **1. Requirements** (done 2026-10-27) | Load `pernocta/requirements/*.md` (record-format §7): YAML front matter with `ruamel.yaml` (§5), heading slugs, the body kept byte for byte. `satisfies` resolves to requirements and their sections (D7 for one that doesn't exist); pernocta writes the reverse-link block (RL2 when it is out of date); D6 for coverage gaps. Requirements in the API's `get`, `list` and `pernocta://requirement/…`, and `pernocta req new`; otherwise people edit requirement files by hand |
| **2. Authoring** (done 2026-10-27: api.md §4.9–§4.10, cli.md §5.7. Three generic writes, `create`, `update` and `remove`, rather than one per record type; `remove` takes owned ports and connections and refuses while anything else refers to the record; `accept` waits for ADR 0019's deferred procedure; the pure edits are in `pernocta.authoring`, between the API and the store) | API write operations, then CLI commands over them (cli.md §6): `element add\|edit\|move\|remove\|bind\|accept`, `port add\|edit\|remove`, `link`, `invariant add`, and `template use` (an instance, with `templates` entries, or with `--copy` as a starting point). Each validates the changed model in memory and refuses a change that would make it fail to load; refuses on files changed meanwhile (`StaleWrite`); takes an `actor`; and returns the records written, the files changed and the findings the change adds. An element's `lifecycle_status` is set like any other field |
| **3. Reading code** (done 2026-10-27: `src/pernocta/code/`, pack-api.md §8, `pernocta pack fetch`, K15; SCIP waits for the code index, as ADR 0020 says) | Tree-sitter support in the core, offered to packs through `pernocta.packapi`; SCIP support behind the same interface, as far as the ADR puts it in this slice |
| **4. The Python pack** (done 2026-10-27: `packs/python/0.1.0/`; the binding interface, pack-api.md §9; the code index, `src/pernocta/code/index.py`; D1, D4, D8 and K16, `src/pernocta/check/bindings.py`; ranges in `get`. `python.symbol` values and `pep440` versions wait until quakelog needs them) | pernocta's first real pack, in the repository's `packs/`: the `binding` capability (`python:quakelog.sync` → files and symbols) on the core's Tree-sitter support, `python.symbol` values, `pep440` versions. It needs the binding interface in pack-api.md (listing definitions, canonical names, existence, containment; ADR 0004). Then drift between code and model: D1 (a binding to code that doesn't exist), the bound, planned and unmapped states (P9), D4 (unmapped code), and code locations, with ranges, in `get` |
| **5. quakelog** (moved: phase 3's acceptance test, modelled with the GUI and the CLI) | `pernocta init` in `portfolio/quakelog/repo`; its requirements and structure written through the CLI (M0); its elements bound to the existing skeleton (M1); the friction log quakelog's plan asks for |

**Slices 3 and 4 are the GUI** ([phase 3](../phases/phase-3-gui.md), planned 2026-10-27):
the core for a GUI (views and scenes, layout, caching, change notifications, kinds and
types in the API, the UI server), then the web app. What this line once listed for slice
3 is placed there: the in-memory cache leads to the SQLite working store; the code index
stays in memory; the MCP server, SCIP, the JSON pack, the integration runner and the change
journal follow; the Mermaid exporter is deprioritised. Step 5 below, quakelog, becomes
phase 3's acceptance test.

### Decided (2026-10-26, 2026-10-27)

1. **Lifecycle is a field on elements, `lifecycle_status`** ("status" alone is too vague;
   "phase" was considered). Its values: `proposed`, `planning`, `requirements_analysis`,
   `design`, `implementation`, `testing`, `deployment`, `maintenance`, `deprecated`,
   `decommissioned` ([ADR 0019](../decisions/0019-lifecycle-status.md), proposed). It is a thin layer for now: set arbitrarily, like any field, with no
   provenance, acceptance or arbitration procedure. Those wait for real usage data. This
   lifts part of structure-format D-5's deferral.
2. **Git alone tracks authorship** for the foreseeable future. The change journal and its
   commit trailers (ADR 0001) are deferred; so is any `accept` command.
3. **API write operations stay separate from store operations.** Slice 2 writes files
   directly through the store, which departs from ADR 0001's write path (validate, apply in
   a SQLite transaction, then rewrite files): nothing needs SQLite yet. So that the
   working store can be put between the two later, the API's write operations never write
   files themselves: they validate, then hand a change to the store. The files remain the
   source of truth throughout.
4. **Tree-sitter and SCIP are first-class**, not Python's `ast`: reading code must not
   favour one language over others (P10). **The core owns both** and offers them to pack
   code. Allow-listed pack dependencies wait until something needs them; if Tree-sitter
   grammars need them straight away, they come in the next pass.
5. **Bindings are found and validated with Tree-sitter and SCIP,** in both directions: from
   existing code to an element (new or existing), and from an existing element to the code
   written for it ([ADR 0020](../decisions/0020-reading-code.md), proposed). Model files
   hold only binding strings; locations are derived, with ranges (lines from 1, columns in
   code points). Slice 2's findings: D1 (graded by `lifecycle_status`), D4 and D8
   (ambiguous bindings); rename suggestions, D2 and D3 wait. Grammars come bundled in one
   core dependency (`tree-sitter-language-pack`), reconsidered only if its costs prove
   prohibitive; SCIP arrives with the code index (slice 3).
6. **The JSON pack and the Mermaid exporter** wait for the next slice.

### Superseded: how packs read code

Raised 2026-10-26 with three options: the core owns the machinery, packs declare allowed
dependencies, or both. Decided 2026-10-27: both, with the allow-list deferred until
needed (decision 4 above).

## 7. Phase 1 status

Resolved 2026-10-13: Phase 1's exit criteria were revised. Hand modelling and the
readability check are deferred until tools exist, and JSON Schemas come from the core's
data model. ADRs 0001–0006 are all accepted. Spec v1 is drafted as
[record-format.md](../spec/record-format.md) and awaits review; its example project
([`examples/records/pernocta/`](../spec/examples/records/pernocta/)) is the first fixture
for core slice 1.

## 8. Open questions

1. ~~Source of truth~~ Resolved (ADR 0001, ADR 0002).
2. ~~Phase 1 exit criteria~~ Resolved (§7).
3. ~~ADRs 0003–0005~~ Accepted.
4. ~~CLI library~~ Resolved (2026-10-22): Click (§5).
5. **Known mismatches as errors.** G9 grades a known mismatch (values the producer
   definitely sends that the consumer doesn't accept) as a warning; partial-knowledge §5
   leaves it configurable. Because abstract types are open world, a connection carrying a
   response into a port of requests is only a known mismatch, never impossible, which is
   good motivation to make known mismatches errors. To decide (project owner, 2026-10-22).

## 9. Features for later

- **Conformance to a modelling standard.** A project may want to require that its model
  follows one standard: for example, only C4 kinds, at levels that nest the C4 way. A pack
  such as `c4` makes the standard available without requiring it; enforcing it would be a
  project setting, checked as findings. Raised 2026-10-17.
