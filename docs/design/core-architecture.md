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
| P10, [ADR 0009](../decisions/0009-core-is-format-agnostic.md), [ADR 0011](../decisions/0011-type-sources.md) | No built-in language, data format, protocol, type-source format or version scheme. All are plugins |
| P11 | Element kinds and building blocks come from registries that plugins extend |
| P14, [ADR 0008](../decisions/0008-declarations-denote-sets.md) | Declarations are sets: defaults are ⊤, checks are graded, domains are pluggable |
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
  - Records are flat and reference each other by ID; hierarchy is a `parent` field.
  - One file per record type (`elements`, `ports`, `connections`, `protocols`, `kinds`,
    `views`), sorted by ID, in one canonical form, read with `tomllib` and written by our
    own emitter.
  - JSON Schemas generated from the data model validate the parsed records.
- **Provenance comes from git commit trailers**, produced from a change journal by a
  `prepare-commit-msg` hook.
- **A record-level git merge driver** ships as an integration.
- **LikeC4 is dropped.** Diagrams come from the browser GUI and a Mermaid exporter.

## 3. Repository and package layout

The core and its first plugins live in one uv workspace at the pernocta repository root.
Each plugin is its own distribution, built against the same public plugin API that
third-party plugins would use (ADR 0009).

```
pyproject.toml                   # uv workspace root
src/pernocta/                    # the core distribution
  model/        # Element, Port, Connection, IDs, kinds: pure data, no I/O. Elements hold
                #   parent and children links in memory, though files store only `parent`
  types/        # type expressions: parsing, canonical text, three-valued subtyping (types.md)
  sets/         # Domain protocol, generic finite-poset and interval domains, grades, propagation
  plugins/      # plugin host: entry-point discovery, registries
  store/        # model files: TOML load, validation, canonical emitter, shards, file hashes (§2)
  journal/      # change journal → commit trailers (provenance, ADR 0001)
  requirements/ # Markdown requirements: front matter, link resolution, reverse-link blocks
  index/        # SQLite cache (derived, rebuildable)
  link/         # bindings → code, most-specific-wins, derived states (planned, unmapped, …)
  check/        # findings: D1–D8, F*, graded set checks
  api.py        # the one core API used by cli/ and mcp/
  cli/          # `pernocta …`
  mcp/          # MCP server (official Python SDK)
plugins/
  # Topic plugins, one idea each (ADR 0013), for example:
  #   pernocta-messaging  request, response, event, error; message and stream protocols
  #   pernocta-deps       build, test and development requirements
  #   pernocta-patterns   MVC, client-server, layered
  #   pernocta-concurrency  queues, locks, threads
  pernocta-testkit/   # synthetic language, protocols and domains for testing the core
  pernocta-mermaid/   # exporter: views → Mermaid (renders on GitHub/GitLab without tools, P13)
  pernocta-git/       # integration: record-level merge driver, prepare-commit-msg trailer hook
  pernocta-python/    # language adapter (Tree-sitter, scip-python); python.call and python.import
                      #   protocols; python.type and python.symbol domains; PEP 440 versions
  pernocta-json/      # JSON payload domain (a JSON Schema subset)
  pernocta-http/      # http protocol; OpenAPI type sources
  pernocta-sql/       # sql.* protocols; DDL type sources
tests/                           # core tests: only pernocta-testkit installed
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

| Plugin type (entry-point group) | Provides |
|---|---|
| `pernocta.domains` | `Domain` implementations |
| `pernocta.version_schemes` | `parse(str) → key`, a total order, range syntax. The core wraps it in an interval domain |
| `pernocta.protocols` | Protocol definitions: roles, messages with their types, sequence, `over`, and an attribute schema (JSON Schema) for `attrs.*` on ports and connections, plus optional Python hooks |
| `pernocta.type_sources` | Resolve `<domain>:@<path>#<fragment>` references: parse a type-source file and turn a fragment into a type in the plugin's domain |
| `pernocta.languages` | Per [ADR 0004](../decisions/0004-bindings.md): list definitions in a file; build canonical symbol names; check existence (three-valued); answer "is A inside B?"; suggest renames; module-level imports. Later: SCIP or language-server semantics (references, call edges). Also maps native types into domains |
| `pernocta.kinds` | Element kinds and building blocks: a **declarative definition** (refines, attribute schema as JSON Schema, defaults, roles) plus optional **Python hooks** for invariants and verification that data can't express |
| `pernocta.types` | Named types: abstract types and which domain values implement them (for example JSON values implement `request` and `response`) |
| `pernocta.exporters` | Model → another format (Mermaid, SARIF, JSON) |

**Where the meaning of attributes lives.** A kind or protocol plugin supplies two
things:
- **a declarative part** (data): what it refines, the JSON Schema of its `attrs.*`,
  defaults, roles, messages and their types
- **a code part** (Python functions, registered through the plugin's entry point): checks
  and verification that data can't express

For example, a `mutex` kind's capacity rule, or a check that bound code actually takes the
lock. The core validates `attrs.*` against the schema, calls the hooks, and attaches no
meaning of its own. Project-local kinds and protocols (`kinds.toml`, `protocols.toml`)
have only the declarative part.

Rules for the core:

- **No technology names in core code.** A grep for `json`, `http` or `python` under
  `src/pernocta/` should find only pernocta's own needs (for example reading
  `pernocta.toml`), never modelled-system knowledge.
- **Pure functions over immutable model snapshots.** I/O lives only in `store/`,
  `index/` and plugin calls.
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
| CLI | `argparse` (stdlib) at first | yes |
| Tree-sitter, SCIP | `py-tree-sitter`, protobuf bindings, or `scip print --json` | **plugins only** |
| Dev | uv, pytest, hypothesis (property tests for the lattice laws), pyright (strict), ruff | dev only |

Minimum Python: 3.12.

## 6. Slice 1, in five steps

Goal: `pernocta check` produces graded findings on a hand-made model, with only the
testkit plugin installed. The first fixture is the spec's example project
([`docs/spec/examples/records/pernocta/`](../spec/examples/records/pernocta/)).

| Step | Content | Status |
|---|---|---|
| **1. Data model and TOML store** | Records, IDs, names; the model snapshot with parent and children navigation; the canonical emitter (C1–C11); the loader with errors and findings (D7 broken reference, S1 non-canonical, S2 parent cycle, S3 duplicate name, S4 stray view position); shards; write-only-what-changed saves; JSON Schemas generated into `docs/spec/schemas/v1/` | **Done** (2026-10-15). `src/pernocta/model/`, `src/pernocta/store/`; 53 tests, including a property test of emit → load → emit and byte-identical round trips of the example |
| **2. Type expressions and set domains** | Three-valued verdicts with reasons; the domain interface; the generic finite-poset and range domains; intervals `[must, may]`, `unify` and the four grades; the type-expression parser, canonical text, named types, and sound three-valued subtyping and emptiness | **Done** (2026-10-15). `src/pernocta/sets/`, `src/pernocta/types/`; 51 tests, including lattice laws, range sets against brute-force membership, and engine soundness against an explicit model of values |
| **3. Plugin host, registries and core vocabulary** | See the plan below | next |
| **4. Graded checks and isolation** | Protocol and role agreement across connections; kinds fit; `carries` within the protocol's message types; flow grades against both ports; version intervals; `carries` keys against protocol messages. Isolation: the trigger and data graphs over ports, through elements' `affected_by` lists (absent lists and `unknown` kinds as possible edges), giving "holds" or "possible violation" | |
| **5. CLI** | `pernocta check [--format text\|json]`, `pernocta show <id or path>` | |

### Step 3 plan

Inputs:
- [ADR 0013](../decisions/0013-ports-parents-isolation.md): connection kinds as a field;
  one-way, single-typed ports with `affected_by`; parents as wrappers with derived ports;
  isolation; a minimal vocabulary
- [ADR 0009](../decisions/0009-core-is-format-agnostic.md): everything technology-specific is
  a plugin
- types.md T-8: owner-first names

| Part | Content |
|---|---|
| **3a. Model revision** | record-format revision 3: ports get `direction`, `kind`, one `type` and `affected_by`; connections and protocol messages get `kind`; protocol `refines` becomes optional; the `isolation` record and the `I-` prefix. New findings S5 (wrong direction), S6 (parent with bindings), S7 (undelegated parent port), S8 (malformed `affected_by`). Regenerate the schemas; rewrite the example project to match |
| **3b. Derived structure** | On the model snapshot: which ancestors expose each port (the lowest-common-ancestor rule, record-format §3.9); each element's exposed ports; a parent's composed input-to-output relation. These are pure functions of the records, used by views, checks and isolation |
| **3c. Core vocabulary** | Defined in code, not by a plugin: the types `any` and `nothing`; the kinds `trigger`, `data` and `unknown`; the element kind `unit`; the virtual input `unmodelled`. Nothing else |
| **3d. Plugin API** | One entry-point group, `pernocta.plugins`. Each entry point returns a `Plugin` with an `id`, a version, and optional contributions: kinds, protocols, named types, domains, version schemes. Later contribution types (type sources, language adapters, exporters, integrations) are added as further optional fields, so existing plugins keep working |
| **3e. Registries** | Assemble one read-only registry from the core vocabulary, the enabled plugins and the project's `kinds.toml`, `protocols.toml` and `types.toml` (the project acts as the plugin `custom`). Checks at assembly: every name is in its owner's namespace (`python.*` only from the plugin `python`); no duplicates; `refines` chains are acyclic. Each failure names the plugins involved. The registry is the type engine's `Environment`, and provides the kind poset and the protocol hierarchy |
| **3f. Activation** | Only plugins listed in `pernocta.toml` `[plugins] enabled` are loaded. A plugin that is enabled but not installed is a finding, and everything it would have provided becomes *unknown* (P14), never an error |
| **3g. Test plugin** | `plugins/pernocta-testkit`, a uv workspace member with a real entry point: a toy domain, a dotted version scheme, protocols with trigger and data messages (including a request/response pair), kinds and abstract types. The core's tests install only this |
| **3h. Tests** | Port exposure on nested elements, regrouping included; discovery through entry points; namespace enforcement; conflicts; missing plugins become unknown; project contributions merge; deterministic registry order; the types.md §6 import example end to end through the assembled registry |

Isolation is checked in step 4. Topic plugins and language plugins come in slice 2 onwards.

#### Open questions for step 3

1. **Pairing a request with its response.** With one-way ports, a call that returns a value
   is two connections: caller → callee (a trigger carrying the arguments) and callee →
   caller (data: the result). Proposal: the reply connection names its request connection
   in a field `exchange = "C-…"`, and both share the request's protocol, whose message
   sequence orders them.
2. **Base element kinds.** With only `unit` in the core, kinds such as `system`, `component`,
   `actor`, `external` and `store` need a plugin. One small plugin for them, or spread them
   across the topic plugins?

Resolved on 2026-10-16:
- the effect notation and joins: not adopted; kinds are a field, and inputs and outputs
  are related by `affected_by`
- which way `depends` reads: the kinds are now `trigger` and `data`
- when isolation is implemented: slice 1, step 4

Moved to slice 2:
- the SQLite working store, with its write-through and change journal (ADR 0001)
- requirement files and their reverse links
- the Mermaid exporter
- the Python and JSON plugins, run against quakelog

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
4. CLI library: stay on `argparse`, or adopt one (Click, Typer) from the start?
