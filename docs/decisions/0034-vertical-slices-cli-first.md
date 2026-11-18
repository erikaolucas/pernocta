# ADR 0034: Vertical slices in layers, and a git-like command line first

**Status:** accepted (2026-11-16, project owner).
**Amends:** FOUNDING §1 (the purpose), P6 (the primary interface) and §5 (what the
month-six gate judges); [ADR 0028](0028-mcp-server-first.md) (the order of work);
[ADR 0029](0029-structural-diffs.md) §3 (the order of formats);
[ADR 0030](0030-two-languages-import-edges-ci-gate.md) (what declared `requires`
connections are); [ADR 0027](0027-exported-diagrams-gui-paused.md) (the Mermaid exporter
leaves the near plan).
**Builds on:** [ADR 0031](0031-measurement-before-features.md),
[ADR 0032](0032-tests-verify.md).

## Context

The project owner's direction of 2026-11-16:

- Vertical slice architecture is the first-class architecture and way of developing.
  pernocta should follow it and model it well. Reducing unnecessary interconnectedness is
  a goal with precise measures.
- The first-class feature is a command line like git's, reporting on structure as git
  reports on files: local structural changes, structural diffs and so on. MCP comes
  second. Pictures come last.
- Slices sit in layers. The command line and the MCP server are slices of an interface
  layer; check, diff, authoring and the rest are slices of a layer of operations; a
  consistent API between the two keeps the choice on each side independent of the other.
  "Slices never require slices" holds among siblings, within one layer.
- Slices register themselves. Adding a feature adds no code to the command line or the MCP
  server, and no list of features is kept anywhere: adding or removing one changes nothing
  else in the codebase.
- Features are a construct pernocta must model: work divided by feature is what kanban
  boards, Gantt charts and trackers already handle. What a feature is (requirements,
  elements, or most likely both) is not settled.
- A model is a systems-engineering view of the project, not something scraped from the
  code. `requires` is the dependency of one feature on another.
- The fundamental goal is to nudge people and agents toward good long-term
  systems-engineering decisions by default; integration with existing tools is the second.
- Guaranteeing test coverage, or selecting tests, is not a goal: other tools do that, and
  integrating with them is the feature.

Where pernocta stands:

- **Its outer ring is cut by technical layer, not by feature.** Every operation is spread
  over `api/session.py` (fifteen operations in one class), `api/results.py`, `text.py`,
  `cli/__init__.py` (every command, 1,012 lines) and `mcpserver/tools.py` (every tool).
  Adding ADR 0029's `diff` would touch all five, and three test files.
- **Its core is compiler-shaped.** Every command loads, resolves and checks the whole
  model: model, sets, types, registry, store, code, requirements and check are about 11,100
  of 18,800 lines. Slicing that by feature would duplicate it.
- **Its dependency graph** (lifted by hand, ADR 0030, 2026-11-13): 18 elements, 62 edges,
  propagation cost 48%. `store`, `registry`, `code` and `requirements` form one cycle,
  and `api` is a hub every frontend passes through.
- **Its model mirrors its packages** (ADR 0028 §4, at C4's levels) and has no
  requirements, so pernocta's own features are not modelled at all.
- FOUNDING P6 makes the MCP server the primary interface; ADR 0028 put it first; ADR
  0029's diff waits behind the Mermaid exporter.

## Decision

### 1. The purpose (FOUNDING §1)

pernocta's first aim is to **nudge whoever works on a codebase, person or agent, toward
good long-term systems-engineering decisions by default**: structure that stays flexible,
open, maintainable and testable. Seeing and steering a codebase at the level of intent and
structure is how it does that. The second aim is **to work well with the tools around a
project**, which includes connecting software together, the second aim until now.

A nudge is one of three things, and never a refusal or a rewrite (P2):

- a **default**: what `init` proposes, what templates hold;
- a **cost shown when it is incurred**: `status` and `diff` say what coupling a change adds
  (§2, §7);
- a **graded finding**, info unless a person raises it (P9, P14).

A nudge people learn to ignore is noise, and is measured as such (ADR 0031 §3).

### 2. The command line first (FOUNDING P6)

P6 becomes: *The API is the product. The command line is the primary interface, modelled
on git: it reports on structure as git reports on files. The MCP server is the second
interface over the same operations. Anything one can do the other can, unless the
operation belongs to one interface (§3).* Agents use git-like command lines well; MCP keeps
what only it has: typed results, resources, change notifications and prompts.

The git-like commands:

- `pernocta status`: the working tree against `HEAD`, short. It lists the records added,
  changed and removed, the elements whose bound code changed, the unmapped files, the
  findings added and resolved, and the change in coupling (§7).
- `pernocta diff [<base>] [<head>]`: ADR 0029, unchanged in content.
- `pernocta log [<ref>]`: the commits that changed a record, or its element's bound
  code, newest first.
- `pernocta show <ref>@<rev>`: a record as it was at a git revision.

All four need one core piece: model files read at a git revision behind `files.py`, as
ADR 0029 §1 planned. Like every command they take `--format json` and keep cli.md's exit
codes.

ADR 0029 §3's formats are built in this order: text, JSON, Markdown (its tables, without
the Mermaid flowchart), and LikeC4 last.

### 3. Vertical slices, in layers

A **layer** is a parent whose children are slices, with an API that is the only way across
it. A **slice** is one feature from end to end *within its layer*: deleting the feature
deletes the slice, and nothing else changes. Not every feature sits at the same level.

pernocta has two layers above its kernel, and the API between them:

- the **interface layer**: the command line and the MCP server. Each slice owns one
  channel's conventions: parsing, help, completion and exit codes; or the protocol,
  resources and notifications;
- the **operations layer**: `check`, `diff`, `authoring` and the rest (§4). Each slice owns
  its operations, their results and text, and its tests;
- the **API** (`pernocta.api`) between them, through which every interface reaches every
  operation. With *m* interfaces and *n* operations the work is *m* + *n*, not *m* × *n*, as
  LSP makes it for editors and languages.

The rules:

1. **Siblings never require siblings.** Within a layer no slice requires another. Code that
   two slices both need moves into the API or the kernel.
2. **Across layers, through the API.** Rule 1 allows dependencies between layers. pernocta's
   own layout routes them all through the API, so interfaces and operations never name
   each other.
3. **Slices register themselves.** An operation slice registers its operations with the API
   as data:
   - name, summary and help;
   - parameters as a schema;
   - result type and schema;
   - text rendering;
   - whether it writes;
   - what only one interface uses: a CLI command's positional arguments and completion
     sources, an MCP prompt or a tool's annotations.

   Each interface presents every registered operation from that data. The CLI builds its
   commands, help and completion. The MCP server answers `tools/list`, `tools/call`,
   `prompts/list` and `prompts/get`, with the output schemas. No list of features is kept
   anywhere: the API finds the operation slices by their directory, in name order (P7).
   Adding a feature adds a directory, and removing one deletes it; neither touches an
   interface, the API or the kernel.
4. **Registering is cheap.** A slice registers when it is imported and defers its heavy
   imports to the call, so the command line starts without loading every feature.

**Registering with the API, not with each interface.** The alternative is an operation
module calling the command line's and the MCP server's own registration. Rule 1 allows it,
but every operation then knows every interface, and a third interface (HTTP, a language
server) means changing every operation. Through the API it means changing none. The price
is that the registration data must say everything an interface needs: where it can't, the
data gains a field, and an interface never gains a special case for one operation.

**The pattern repeats.** A layer is wherever a parent's children are interchangeable
behind an API:

- **packs** already are one, the registry being their API;
- **the check families** could be: bindings, kinds, templates, invariants, and D2 and D3
  behind the checker;
- **exporters** could be, if more are added: LikeC4, SARIF and Mermaid behind `export`.

Which layer a new feature belongs in is decided when it arrives.

**Known names.** The interface layer and the API are ports and adapters (Cockburn's
hexagonal architecture): the command line and the MCP server are driving adapters, and the
API is the port. Slices that register themselves into a layer are the plugin, or
microkernel, pattern. Vertical slices (Bogard) organise each layer.

**For the projects pernocta models, this is the default, not an assumption.** The kinds for
slices and layers, and their rules, come in a pack (P11) that `init --guided` (ADR 0030 §7)
proposes. A library, compiler or pipeline can decline it, as pernocta's own kernel would.
What doesn't depend on the architecture, the measures of §7 and features (§5), stays in
the core.

**Invariants over element kinds.** `from`, `to`, `within` and `unless_through` take fixed
sets of IDs today. An invariant stating rule 1 has to list every slice, and a slice added
later is not covered until someone adds it, which breaks rule 3: adding a feature would
mean editing the invariant. Invariants therefore gain **selection by element kind**: where
an invariant names elements, it may name a kind instead, and it then covers every element
of that kind, including those added later. This ADR's acceptance is the friction-log entry
ADR 0031 §5 asks for. Modelling the slices (friction log, 2026-11-16) found two refinements
for the same design to consider:

- `no_path` between the members of one set must not count a path from a member to itself;
- rule 1 is about siblings, so a selection may need restricting to the children of one
  parent.

More invariant semantics will follow, each under ADR 0031 §5. Their possibilities are
recorded in the friction log as they appear.

### 4. pernocta's own layout

```
src/pernocta/main.py                   the entry point: `pernocta` the command line, `pernocta mcp` the server
src/pernocta/interfaces/cli/           the command line: commands, help and completion from what is registered
src/pernocta/interfaces/mcp/           the MCP server: protocol, resources, notifications
src/pernocta/api/                      the API: registration, dispatch, Session, results
src/pernocta/operations/<operation>/   its operations, results and text, and their registration
src/pernocta/<kernel packages>/        where they are now
tests/operations/<operation>/   tests/interfaces/<interface>/   tests/kernel/   tests/system/
```

- **The API** gains registration and dispatch. `Session` keeps loading, caching,
  revisions, resolution and write transactions; the operations move to their slices.
  `pernocta.api` still offers each operation to Python callers. api.md describes
  operations, as it does now, and cli.md the commands the CLI presents.
- **Result schemas** are generated from the registered results, as the MCP tools' are now.
  The MCP server's text content stays the operation's text, which the CLI prints.
- **The one sibling dependency in the interface layer today**, `cli` requiring
  `mcp_server`, has two causes, and both go away:
  - `pernocta mcp` becomes the entry point choosing an interface;
  - `init --mcp` becomes an operation slice, `mcp_registration`, writing `.mcp.json` as
    other operations write files.
- **MCP prompts** are registered by the operation whose text they carry: `review_drift` by
  `check`, `scope_change` by `context`, `propose_structure` by `diff`. The MCP server reads
  resources through `show`'s operation. Change notifications are the MCP server's own.
- **`export --serve`** is `export_likec4`'s: a long-running operation.
- **The check families** are already one module each and could become a layer of their
  own; not now.
- **The kernel is levelled, not sliced.** The cycle between `store`, `registry`, `code` and
  `requirements` is broken as a step of its own.

The slices:

| Slice | Layer | Command line | MCP | Code today |
|---|---|---|---|---|
| `cli` | interfaces | | | `cli` |
| `mcp` | interfaces | | | `mcpserver` |
| `init` | operations | `init` | | `api.session.init`, `cli` |
| `check` | operations | `check` | `check`, prompt `review_drift` | `api.session`, `text`, `cli`, `mcpserver` |
| `show` | operations | `show` | `get`, `list`, resources | `api.session`, `text`, `cli`, `mcpserver` |
| `context` | operations | `context` | `context_for_change`, prompt `scope_change` | `api.context`, `cli`, `mcpserver` |
| `authoring` | operations | `element`, `port`, `link`, `unlink`, `invariant`, `view`, `template use` | `create`, `update`, `remove`, `use_template` | `api.writes`, `authoring`, `cli`, `mcpserver` |
| `new_requirement` | operations | `req new` | `new_requirement` | `api.session`, `cli`, `mcpserver` |
| `format` | operations | `format` | | `api.session`, `cli` |
| `packs` | operations | `pack lock`, `install`, `fetch`, `list` | | `api.session`, `api.install`, `cli` |
| `export_likec4` | operations | `export likec4`, `--serve` | | `export`, `cli.serve`, `api.session` |
| `mcp_registration` | operations | `init --mcp` | | `mcpserver.registration`, `cli` |
| `status` | operations | `status` | | new |
| `diff` | operations | `diff`, `apply` | `diff`, `apply`, prompt `propose_structure` | new (ADR 0029) |
| `log` | operations | `log` | | new |

The command line and MCP columns say what each operation registers for each interface, not
lists either interface keeps.

### 5. Features

What a feature is stays open: requirements, elements, or, most likely, both. The working
assumption is that a feature has an element, its slice (each operation slice in §4 is one
feature), and that requirements link to that element through `satisfies`, as any
requirement links to structure now. Whether a feature needs a record or a kind of its own
is decided in an ADR of its own, when the friction log asks.

Whatever a feature becomes:

- tracker items (Jira, Linear, GitHub Issues) are linked through `references`
  (FOUNDING §2);
- schedules and assignments stay in the tracker (FOUNDING §4);
- `requires` is a dependency in the code, not an order of delivery: "B after A" on a Gantt
  chart is not always one.

### 6. `requires` is declared; imports are evidence

A declared `requires` connection is intent: a slice using the API or the kernel, or a
dependency inside the kernel that the design wants stated. Interfaces and operations never
require each other (§3, rule 2); an interface reaches an operation at run time, as a
`trigger` through the API. Import edges (ADR
0030 §2) are extracted and derived, never written, and D2 and D3 compare the two (ADR
0030 §4). This is P1 as written: imports are extracted, grouping and intent are authored.

The 62 connections lifted by hand on 2026-11-13 are authored copies of what the Python pack
will extract. They are removed when ADR 0030 §2 and §4 land, and the extracted graph
replaces them.

### 7. Measures of interconnectedness

`pernocta check --stats` reports, over the declared graph and, once it exists, the
extracted one:

- **propagation cost**: the share of element pairs (*a*, *b*) where *a* reaches *b* along
  `requires`, each element reaching itself (MacCormack, Rusnak and Baldwin 2006; Lakos's
  CCD is the same sum, normalised differently). It is the expected share of the project a
  change to one element can affect;
- **cycles**: strongly connected components of more than one element;
- **edges between sibling slices**, which §3's rule 1 says should be none;
- **undeclared edges**: the number of D2 findings;
- **scattering**: slices per requirement, once features are settled (§5).

`status` and `diff` report how a change moves each of these. No thresholds until the
friction log asks for them.

### 8. Tests

pernocta does not guarantee coverage and does not select tests. Tests are laid out by
slice (§4), so a slice's tests are a directory, and a tool that selects tests (Tach,
Pants, Nx, pytest-testmon) can be given the slice graph. That integration comes later,
under P5. ADR 0032 (tests as elements that verify) is unchanged.

### 9. Order of work

1. This ADR.
2. pernocta's intended slices modelled in `pernocta/`, as `proposed`, in their two layers.
3. Invariants over element kinds (§3), so that pernocta's model can state rule 1 for
   slices it doesn't have yet.
4. The outer ring refactored toward the model:
   - the entry point;
   - the API's registration and dispatch;
   - the two interfaces presenting what is registered;
   - the operations moved into their slices, one at a time, with the model's bindings
     following the code.
5. `status`, `diff` and `log` as the first new operation slices, with the git revision
   source.
6. ADR 0030's import edges with D2 and D3, and the measures of §7.
7. Then the rest of ADR 0030, ADR 0032, the replay harness and the agent evaluation.

The Mermaid exporter leaves the near plan. The LikeC4 exporter stays as it is, and its
diff styling (ADR 0029 §3) waits for the LikeC4 format.

## Consequences

- **FOUNDING** §1, P6 and §5 are rewritten when this ADR is accepted; CLAUDE.md's project
  and status sections with them.
- **§5's gate** also asks whether pernocta's and quakelog's coupling falls, or stays low,
  as they grow.
- **ADR 0028's agent evaluation** (December 2026) compares the command line with the MCP
  server, as well as with no pernocta at all.
- **Measured by** (ADR 0031): propagation cost and edges between slices on pernocta's
  declared graph at each step, and on its extracted graph from step 5, in the friction
  log; after step 4, two tests of rule 3 for every operation slice: deleting its directory
  leaves the rest loading and passing its tests, with the interfaces no longer offering
  it; and the commit that adds an operation changes no file outside its directory (and
  its tests'); and whether `status` is run before commits, per the log.

## Added on implementation

**Step 2 (2026-11-16):** pernocta's slices, modelled through the MCP tools.

- **Two layers, as parents of kind `custom.layer`:** `pernocta.interfaces` holds `cli` and
  `mcp` (renamed from `mcp_server`), which keep their bindings to today's code and gain the
  kind `custom.slice`. `pernocta.operations` holds §4's thirteen operation slices,
  `proposed` and unbound until step 4 moves their code.
- **Each operation slice requires `core.api`,** the `Session` that stays in the kernel: a
  port on `core` itself would be a parent's port not delegated to a child (S7). Interfaces
  require the API through the connections they already had. No interface requires an
  operation: the connections the first draft had from the command line and the MCP server
  to each slice were removed when registration replaced mounting.
- **A view, `slices`,** draws both layers with the core and the API.

**Step 3 (2026-11-16):** invariants over element kinds (record-format revision 17).

- **`kind:<element kind>`** may stand in an invariant's `from`, `to`, `within` and
  `unless_through`: every element whose `must` kinds include that kind or one refining it,
  including elements added later. An element that only may have the kind isn't selected:
  a graded selection, possibly a member, is left until the friction log asks for it.
- **A path from a member back to the same member doesn't count** for `no_path`, so `from`
  and `to` naming one set say its members are independent of one another.
- **A kind nobody defines is D7,** reported by the registry like any other unknown name.
- **In a template, a kind selection is copied as it is,** so the copy selects the model's
  elements of that kind, not only the instance's. Conformance compares kind selections by
  name.
- **Restricting a selection to the children of one parent is not built.** pernocta's own
  rule needs no restriction: its invariant covers every slice in both layers, the stronger
  form §3's rule 2 keeps. It reports one violation today, `cli` requiring `mcp` for
  `pernocta mcp` and `init --mcp`, which step 4's entry point and `mcp_registration`
  remove.

**Step 4, first part (2026-11-16):** registration and dispatch (api.md §10).

- **Registering is declaring:** a module of `pernocta.operations` lists its operations in a
  module-level `OPERATIONS`, and `pernocta.api.operations.registered()` imports every module
  of the package and collects them. No registry is filled as a side effect of importing,
  so what is registered doesn't depend on what was imported first, and a test can point
  discovery at a package of its own. `pernocta.operations` is a namespace package, with no
  `__init__.py`, so the layer has no file of its own to bind.
- **An `Operation`** is §3's data:
  - its parameters, as JSON Schema with a check each;
  - its result's schema, and the schemas it adds;
  - `run` and its text;
  - whether it writes;
  - `Terminal` for the command line: its command's words, help and exit code;
  - `Agent` for the MCP server: the tool's name, title, description and hints.

  `Operation.call` checks the arguments and runs it, and both interfaces dispatch through
  it.
- **The command line builds a command from each registration.** Arguments, options,
  types, defaults, help and `--format` come from the parameters' schemas, and Click's
  completion covers commands and options. Completing values, such as references, is a
  field for the registration to gain when it is wanted. A command written by hand under a
  registered name is refused at start.
- **The MCP server makes each a tool,** with the output schema from the registration's
  schemas. Its hand-written tools now use the API's argument checks.
- **`format` is the first slice** (`src/pernocta/operations/format/`), presented by the
  command line only, as §4's table says. Its operation is still `Session.format`. Moving
  the work out of `Session` is part of moving each operation. "every file is canonical"
  now goes to standard output with the rest of its text, and `format` gained `--format
  json`.

**Step 4, second part (2026-11-16):** the entry point and `mcp_registration`.

- **`pernocta.main` is the entry point** (`[project.scripts]`). A bare `pernocta mcp`
  serves, importing the server only then, so the command line starts without the MCP
  SDK. `pernocta mcp <command>` is the command line's: the entry point makes the `mcp`
  group that registered commands live in serve when no command follows.
- **`init --mcp` is `pernocta mcp register [--remove] [--yes] [--name]`,** the operation
  slice `mcp_registration`. It holds the registration module, which moved there from the
  MCP server and uses only the SDK's client. `init` no longer knows MCP.
- **No prompt:** without `--yes` it is a dry run, at a terminal or not, and says so.
  Confirming is running it again with `--yes`, the same for a person and an agent, so
  registrations need no notion of asking. `--dry-run` went with the prompt. Its diffs are
  no longer coloured: the text is the operation's, and colour would be an interface's.
- **Operations get an `Invocation`,** not a session: the directory, the actor, and the
  session, opened the first time it is asked for. That is how an operation that needs no
  project (`mcp register`, later `init`) runs.
- **The section's first line** now says `pernocta mcp register`. A section is found by the
  marker's start, so one written by `init --mcp` is brought up to date, as this
  repository's was.
- **The slice invariant holds:** `cli` no longer requires `mcp`. The model gained
  `pernocta.main`, requiring both interfaces and the API.

**Step 4, third part (2026-11-16):** every operation registered.

- **Eleven operation slices now exist:**
  - **One operation each:** `init`, `check`, `context`, `new_requirement`, `format`,
    `export_likec4` and `mcp_registration`.
  - **Several:** `show` (`get`, `list`), `packs` (`pack lock`, `install`, `fetch`,
    `list`) and `authoring` (sixteen commands and four tools).
  - **Still planned:** `status`, `diff` and `log`.
- **The interfaces hold no operation.** The command line is 241 lines, from 1,012: its
  global options, its conventions and the presenter. The MCP tools module is 172 lines,
  from 555.
- **What registration had to gain on the way:**
  - **`notes`:** what the command line writes to standard error, so standard output stays
    the result, as git keeps it.
  - **Option names where they differ:** `--select-findings` for `select`.
  - **Flags for an `enum`:** `--produces` and `--consumes`.
  - **A headline** for `show` and `context`.
  - **A group's help.**
  - **`Invocation.say`**, for `export likec4 --serve`, which runs until stopped.
- **Registrations per interface.** `authoring` registers its commands and its tools
  separately, because their shapes differ. `--as PART=REF` repeated is one thing on the
  command line, and `assign` as an object another for an agent. Both write through the
  same session operations.
- **The `model` argument of writes** is the MCP server's to add, not each operation's.
- **Small changes in behaviour:**
  - `init` names what it created relative to the project's directory.
  - `pack install` checks its source itself.
  - The order of the MCP tools is the operations' names in order, which nothing relied
    on.
  - A write's text says "no change" when it changed nothing.
- **Not yet moved:** the operations' work, their text and the MCP prompts. The fourth part
  moved them.
- **The deletion test, on `export_likec4`:** with its directory gone, `export` disappears
  from the command line and 473 of the other tests pass. The one that fails checks that the
  committed API schema file is current. That file is generated from every registered
  operation, so it is like a lock file: it is regenerated when a slice is added or
  removed. Decided on 2026-11-16: it is not committed. The schema is made from what is
  registered, once per process (`definitions()` is cached, read only), and
  `python -m pernocta.api.schemas` prints it. The test checks only that it is a valid
  schema; the tests that check real results against it guard the shapes. What the file
  gave review, a change to a result's shape shown in a diff, belongs to publishing the
  API, which will compare a release with the last one published; that is still to be
  designed.
- **Tests that set up through another slice's command** are coupling of their own:
  `test_cli_authoring` locks packs with `pack lock` to make its fixture. Deleting `packs`
  would fail tests that aren't `packs`'s. Test layout by slice (§4) needs fixtures that
  call the session, not another slice's command.

**Step 4, fourth part (2026-11-17):** each slice owns its work, text and prompts.

- **The rule for what stays in the core:** what two slices share, or a slice and an
  interface, is the core API's; everything else is the slice's. So:
  - **`get` and `list` stay,** in `pernocta.api.reading` with resolution, scope and code
    locations, because the MCP server's resources read through them.
  - **`init` stays,** because `mcp register` creates a project too.
  - **The write transaction stays** (`pernocta.api.writes.commit`): authoring's writes
    use it, and `status`, `diff` and `apply` will.
  - **`CheckResult` stays,** since the findings resource returns it.
- **What moved:**
  - **Work:** each slice has a `work` module, functions of a session with the signatures
    the `Session` methods had (`check(session, refs, …)`).
  - **Text:** `text` modules. `pernocta.text` keeps findings and references as they read,
    65 lines from 321.
  - **Results and schemas** only one slice returns.
  - **The LikeC4 exporter itself,** which only `export_likec4` used. `core.export` is gone
    from the model, its five `requires` edges now the slice's.
  - **The prompts:** `check` registers `review_drift` and `context` registers
    `scope_change`, in a module-level `PROMPTS`, which `prompts()` collects as
    `registered()` collects operations. `mcpserver/prompts.py` is 19 lines.
  - **Resources** are the MCP server's (`mcpserver/resources.py`), reading through the core.
- **`Session` is 211 lines, from 987.** It loads, keeps revisions, watches, and offers
  `resolve`, `get` and `list`.
- **Divergence from §4:** §4 says the MCP server reads resources through `show`'s
  operation. The resources read the core API instead, so they don't depend on a slice, and
  deleting `show` removes the `show` command and the `get` and `list` tools, not the
  resources. Reading through `show` would make deleting it remove the resources too, which
  is the alternative if resources are a feature of their own.
- **The deletion test, on every slice:** with any one slice's directory gone, `src` still
  type-checks, and the command line and the MCP server start without its commands, tools
  and prompts. No module outside a slice names it, and registering imports no slice's work.
- **Slices use the kernel directly:** 8 of the 11 import kernel packages (`store`, `model`,
  `authoring`, `registry`, `check`), as §6 allows. The model declares only their
  `requires` on `core.api`, and `export_likec4`'s five on the kernel. Step 6's extracted
  imports will report the rest as D2.
- **The tests still cross slices:**
  - **Locking packs:** fixtures lock packs through the core (`conftest.locked`), not
    `pack lock`.
  - **Findings:** tests of the kernel and the Python pack read `session.load().findings`,
    not `check`; only the `--stats` tests use `check`.
  - **Authoring as fixture:** authoring is still the fixture for nine other test files,
    which build their state with `create` and `update`. A writer for fixtures in the core,
    or fixture files, would end that.
  - **Layout:** the tests aren't yet laid out by slice (§4's `tests/operations/<slice>/`).
- **Small changes:**
  - Prompts are listed in name order, as tools are.
  - `export` takes no format, since its slice is LikeC4's.
  - `pernocta.api` no longer exports the moved results, `install_pack` or
    `LIKEC4_VERSION`.


**Step 4, fifth part (2026-11-17):** tests by slice (§4, §8).

- **The layout is §4's:**
  - `tests/kernel/` (36 files);
  - `tests/api/` (6), for the core API: sessions, reading, revisions, the cache,
    registration;
  - `tests/interfaces/cli/` and `tests/interfaces/mcp/`;
  - `tests/operations/<slice>/`, one directory for each of the ten slices. An operation's
    tests through either interface are the operation's, since deleting it removes them.
  - `tests/system/`, for what needs every slice: the schemas of real results, the list of
    commands, tools and prompts, and the Python pack.
  - `tests/api/` is the one group §4 didn't list.
- **`pytest -S check,cli`** (or `-S check -S cli`) runs only the named slices' tests. A
  name is an operation slice, an interface, `kernel`, `api` or `system`. Unknown names are
  refused with the list of known ones. A system test checks that every operation slice and
  interface has a directory of tests.
- **Fixtures go through the core, not through another slice:**
  - `tests/support/records.py` writes records with `pernocta.authoring` and the store.
    Fields are given as `create` takes them, with references by path.
  - Its `canonical` and `rewrite` stand in for `format`; `locked` stands in for
    `pack lock`.
  - No test outside `system/` imports another slice, or runs another slice's command.
- **The interfaces' tests use operations of their own:** `tests/support/sample_operations`
  (`echo`, and `count`, which loads the project, with the prompt `tally`).
  `PernoctaServer` takes the package to present, as `registered()` does, so the MCP
  server's tests need none of pernocta's slices. The CLI's are built with `present`.
- **The deletion test, for tests:** with any one operation slice's code and tests gone,
  every other slice's tests pass. Only `system/` names every slice.

**Step 4, sixth part (2026-11-17):** MCP resources are registered by the slices they
belong to, which settles the divergence from §4 recorded in the fourth part.

- **A `Resource` is registration data,** in a module-level `RESOURCES`, as prompts are:
  - a URI, or a template whose variables are one path segment each;
  - a name, a description and a media type;
  - `read(session, uri, values)`;
  - optionally `listed(session)`, the URIs a template names now;
  - optionally `forms`, other media types such as a requirement's `text/html`.
- **`show` registers 12 of the 13:** the records, the registry names, icons and
  requirements. `get`'s neighbourhoods already link to icons and requirements by these
  URIs. **`check` registers `pernocta://findings`.** No resource slice of its own: every
  resource was already one of those two slices' reads.
- **The MCP server presents what is registered** and keeps following, which works for any
  URI. The resource list changes when what it lists changes, not when a requirement or
  view is added, which only `show` knew.
- **A dependency by URI:** `context_for_change` and `get` hand out
  `pernocta://requirement/…` links, which only `show`'s resources answer. Without `show`,
  `context`'s links name nothing; each still carries the file's path. This is a dependency
  between sibling slices that no import shows, and is still to be decided (rule 1).

**Step 4, seventh part (2026-11-17):** links by URI.

- **The URI scheme is the core's** (`pernocta.api.uris`): a URI is a reference, like an ID
  or a path. The core, `context`, and the slices that register resources all build URIs
  with `uri(...)`, so no slice spells out the URIs another slice answers.
- **Who answers a link is modelled with `custom.links`,** a connection kind of the
  project's own. It has its own graph, so rule 1, which is about `requires`, doesn't apply.
  A link is not a dependency: without its target, the source loads and runs, and its
  links name nothing.
  - `context:links` → `show:resources`: `context_for_change` links requirements.
  - `core.api:links` → `show:resources`: `get` links requirements and icons.
- **The kind stays the project's** until another project needs it (ADR 0031). Promoting it
  to the core, or to a pack, would take an ADR.
- **Still to measure:** whether agents follow these links, or read the file path each one
  also carries. If they read the path, the links and these edges can go.

**Step 4, eighth part (2026-11-17):** `CheckResult` moved into `check`, with its `Stats` and
both schemas, which the slice now registers. Its last reason to be the core's was the
findings resource, which `check` now registers itself.

**Step 5, first part (2026-11-17):** the project at a git revision.

- **Versions first:** ADR 0035 made every file say its format version, so a revision whose
  files are of another version is reported as one that doesn't load, not misread.
- **A git commit is a second source behind `files.py`,** as ADR 0029 §1 planned.
  `pernocta.gittree.Tree` lists the commit once (`git ls-tree`) and reads blobs through a
  `git cat-file --batch` kept open while it is used. Within `files.from_tree(tree)`, every
  read, existence check, listing and walk under the repository comes from the commit, so
  the store, the code index and the checks load a revision with no change of their own.
  - **Nothing is recorded** for a commit's files: a commit never changes.
  - **The packs directory and the grammar cache stay on disk,** even inside the
    repository, as ADR 0029 §1 says.
  - **git's ignore rules don't apply** in a commit, which holds only tracked files.
  - **Symbolic links and submodules are left out:** neither can be followed in a commit.
- **`Session.at(rev)`** gives a `Snapshot` (`rev`, `commit`, `project`), and keeps the last
  8 commits it loaded. Memos are keyed by content, so a revision reuses what the working
  tree parsed for every file that didn't change.
- **`<ref>@<rev>` is the core's reference syntax,** read by `get` only: `show <ref>@<rev>`
  and the MCP tool `get` gained it with no change to either interface but the parameter's
  description. Any other operation refuses it. `GetResult` gained `revision`, and code
  locations have no `uri` at a revision.
- **The model gained `git_history`,** an external with the model files and code a commit
  holds, read by `store` and `code`; `gittree.py` is bound to `store`.
- **Not yet:** a revision without the project is an error. `diff` (5b) will treat it as an
  empty project.

**Step 5, second part (2026-11-17):** two states compared, and the first measures.

- **`pernocta.api.compare`** compares two states, each a loaded project or none (ADR 0029
  §2): records with their fields before and after, lifecycle changes, findings added and
  resolved, and coupling. Revisions and writes now use its record and finding parts, so the
  project has one comparison. A requirement counts as changed when its front matter or its
  text does; a change to its generated block alone, which revisions listed before, is the
  model's change, listed there.
- **A commit without the project is a state, not an error:** `Session.at` gives a snapshot
  with no project, which a comparison treats as empty. Only `get` refuses it.
- **`pernocta.metrics`, a core element of its own,** holds the measures of §7, starting with
  coupling along declared `requires`: propagation cost and cycles. External elements are
  left out of the graph, and only definite edges count. `check --stats` reports both, and
  a comparison gives each side's, with the edges added and removed and the pairs each made
  reachable, and the cycles formed and broken. Which elements count, parents beside their
  children or not, stays open.
- **pernocta's own coupling,** declared: propagation cost 27.3% over 36 elements and 83
  `requires` edges, with one cycle, `store`, `registry`, `code` and `requirements`, the one
  §4 says is broken as a step of its own.
- **Next (5b-ii):** scope, bindings, requirement coverage and invariants, which need each
  state's code.

**Step 5, third part (2026-11-17):** the comparison's code parts (ADR 0029 §2 complete).

- **A state is a project with its code read** (`pernocta.api.states`): a digest of every
  piece of code its bindings name, a `path:` binding's files whole and a symbol binding's
  definitions as their text, and of every file a language pack includes.
  `Session.state(rev)` reads it while that state's files are the ones read, inside
  `Session.at` for a revision, so the comparison itself reads nothing.
- **Changed files come from digests, not from git,** unlike the plan agreed for this part:
  the code is read for the digests anyway, the answer is the same, and it holds for any
  two states, a proposal's included, which git can't see.
- **Scope** lists elements whose bound code changed, by the files it changed in; code
  outside a bound definition doesn't count, and where an element's bindings changed, only
  code both sides name does. Changed included files no binding names are `unmapped`.
- **Bindings, requirements and invariants:** bindings that start or stop resolving or name
  other code; requirements whose satisfiers or sections changed; invariants whose status
  changed or whose kind's graph gained or lost an edge.
- **On this repository,** `HEAD` against a working tree with this part's changes: the
  working tree's state in 0.58 s, `HEAD`'s in 0.19 s, reusing the working tree's parses;
  `core.api` in scope in four files, and its `path:` binding naming one file more.

**Step 5, fourth part (2026-11-17):** `pernocta status`, the first new operation slice.

- **`src/pernocta/operations/status/`:** `work.py` compares the working tree's state with
  `HEAD`'s; `text.py` prints one line a change, in sections left out when empty. The
  command line's only, as §4's table says.
- **Rule 3, measured:** the change that added it touched, outside the slice and its tests,
  only `tests/system/test_offered.py`, whose list of commands names every slice, and the
  model (`pernocta.operations.status` implemented and bound). No interface, no core module,
  no other slice.
- **Its own text, not `check`'s:** the coupling lines `check --stats` prints are `check`'s,
  and a sibling can't use them (rule 1). `status` prints the change in coupling, which
  `check` doesn't, so little is duplicated. Cycles are listed by path, the JSON's by ID.
- **Its first run** reported its own three files as unmapped, with their D4 findings, before
  the model bound them; once bound, the binding was a record change, not code changed.
- **Not handled:** a repository without commits, where `HEAD` names nothing, exits 2 as an
  unknown revision. `git status` says "No commits yet"; whether `status` should compare
  with an empty project there is left until the friction log asks.

**Step 5, fifth part (2026-11-17):** `pernocta diff` and the MCP tool `diff`.

- **`src/pernocta/operations/diff/`:** `diff(session, base="HEAD", head=None)` compares a
  revision with another, or with the working tree; the command takes both as optional
  arguments, and the tool as optional strings. Text and JSON; Markdown and LikeC4 follow
  (ADR 0029 §3).
- **Rule 1 at work:** `diff` prints a comparison as `status` does, and a sibling can't use
  `status`'s text, so the comparison's text moved to `pernocta.text`, which several slices
  already share; both slices now require it in the model. A `State` also carries the
  revision it was read at, so neither slice reaches for `Session.at` itself.
- **Rule 3, measured:** the slice alone touched nothing outside it but the system test's
  lists. The text it shares with `status` touched `pernocta.text`, `status` and the core's
  `State`: the cost of the second user, paid once, as rule 1 says it should be.
- **The tool's description tells an agent its use** (ADR 0029 §5.2): after editing, call it
  without arguments, and the elements it lists are the ones the change touched.
- **An optional argument's metavar** hid its brackets in the usage line; leaving it out lets
  Click name the arguments `[BASE] [HEAD]` from the parameters.

**Step 5, sixth part (2026-11-17):** `pernocta log`; step 5's three slices are in.

- **`src/pernocta/operations/log/`:** history read from git without loading the project at
  any commit. `gittree.history` gives the commits that changed some paths, with the files
  each changed against its first parent (one `git log`), and `gittree.Objects` reads files
  at any commit through one `git cat-file --batch`, which `Tree` now uses too.
- **Records are compared as TOML tables,** by key, and requirements as front matter and
  text (`requirements.parts`, which `compare` now uses as well). Files of any format
  version read, so `log` lists this repository's history from before ADR 0035.
- **Code is matched by file,** as `git log -- <file>`: a commit is in an element's log
  when it changed a file its code, or its descendants', is in, by the working tree's
  bindings. Matching definitions would mean parsing the code at every commit; renames
  aren't followed.
- **Rule 3, measured:** the slice touched outside it the system test's list, and the core
  for what it shares: `gittree` (history, objects) and `requirements.parts`, which
  `compare` uses too.
- **On this repository:** 54 commits; `log` lists the 13 that changed records, and 46 for
  `pernocta.core`, each in about 1.2 to 1.5 s.
- **Markdown output for `diff` is skipped for now** (docs/TODO.md), with LikeC4 after it.

**Step 6, first part (2026-11-17):** import edges extracted, for Python and TypeScript (ADR
0030 §1–§2, its "Added on implementation"). Lifting them to elements, D2 and D3 come next.

**Step 6, second part (2026-11-17):** imports lifted to elements, with D2, D3 and D10 (ADR
0030 §4–§5, amended the same day: `asserted` an attribute, D10 its own finding).

- **On pernocta:** 27 D2, every one a slice importing the kernel, which §6 allows and the
  model doesn't yet say; 2 D3, hand-lifted connections the code no longer has. No D10:
  "slices never require slices" holds in the code too.
- **The slices' use of the kernel is one connection** (project owner), `C-7FXEZQD2` from
  `pernocta.operations:requires` to `pernocta.core:provides`: any child of operations may
  require any child of core. A connection between parents covers the lifted edges between
  their descendants (ADR 0030 §4), so it resolved all 26 of those D2s; its two ports are
  owned by the parents, S7 (info), which is what they mean. The 27th D2, `core.api` →
  `core.sets` from `compare`, is declared like the other dependencies inside the kernel.
  `check` has no warnings.
- **The slices' connections into the core are removed** (project owner): 18, the 13
  slices' `requires` on `core.api` and `export_likec4`'s five on the kernel, all covered
  by the layer's. The other hand-lifted connections wait for a review by hand
  (docs/TODO.md). 256 records; coupling over the declared graph fell from 26.9% to 20.2%,
  since one edge between parents now stands for many between their children, which is
  §7's open question of which elements count.

**Step 6, done (2026-11-17):** §7's measures over both graphs, in `check --stats`,
`status` and `diff`.

- **Coupling of the imports:** propagation cost and cycles over the lifted edges
  (`pernocta.metrics.extracted_coupling`), over the same nodes as the declared graph, so
  the two compare. On pernocta: 25.4% over 109 edges, against 20.2% over 68 declared; the
  same one cycle (`registry`, `store`, `code`, `requirements`).
- **Edges between siblings,** by parent. The core doesn't know which parents are layers,
  since `custom.layer` is pernocta's own kind, so every parent's are counted, the top level
  too. On pernocta, in the imports: 51, all inside `pernocta.core`; none in the two layers,
  so rule 1 holds in the code. The declared graph adds the one between the layers,
  `operations` → `core`, whose parent is `pernocta`.
- **Undeclared edges:** the D2 count, with the imports' coupling. On pernocta: 0.
- **Scattering** waits, as this section says, until features are settled (§5).
- **`status` and `diff`** report how a change moves each: a section `coupling of the
  imports` beside `coupling`, with the edges between siblings and the undeclared edges
  when they change. A lifted edge has no connection, so `EdgeChange.connection` may be
  `null`.
- **Not done:** the remaining hand-lifted connections, which wait for the project owner's
  review (docs/TODO.md).
