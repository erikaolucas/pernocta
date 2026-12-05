# Friction log

What using pernocta was like, in dated entries, newest last. Every slice step and every
modelling session on quakelog or on pernocta itself ends with an entry
([ADR 0031](decisions/0031-measurement-before-features.md) §1). Later ADRs cite entries
here as their evidence.

Each entry records:

- **What:** what was modelled or built, and on which repository.
- **Time:** minutes spent on the model, apart from the code.
- **Records:** records written or changed, and records per thousand lines of bound code
  (budget: 3 for a coarse model, 15 with ports and connections on boundaries).
- **Couldn't say:** what the format or the tools could not express.
- **Findings:** which were useful, which were noise.
- **Agent:** what the agent did with the MCP tools, once there are some.

## 2026-11-10: ADRs 0026–0032 accepted; GUI deleted

- **What:** a step back from building. Accepted the tree model with instance records
  (0026), LikeC4 and Mermaid exports with the GUI paused (0027), the MCP server first and
  dogfooding (0028), structural diffs (0029), Python and TypeScript with import edges, D2,
  D3 and the core kind `requires` (0030), measurement before features (0031) and tests
  that verify (0032). Deleted the GUI's code: layout, scenes, the UI server, the web app
  (last in commit `5f0910e`).
- **Time:** no modelling this session.
- **Records:** baseline from the spec example: 58 records (14 elements, 16 ports,
  8 connections, 1 invariant, 2 types, 1 kind, 1 view, and 15 template records) for the
  292 lines of quakelog's code, about 200 records per thousand lines. More than ten times
  the upper budget.
- **Couldn't say:** nothing new. The reasons for the ADRs were the design, not usage:
  instance elements that stand for nothing in the system (four of fourteen elements in the
  spec example), and a layout engine needed only for overlapping parents.
- **Findings:** none recorded yet; there is no usage. This is the gap the entries from here
  on close.
- **Agent:** no MCP server yet.

## 2026-11-10: record-format revisions 13 and 14

- **What:** implemented ADR 0026 (a tree; instances as `T-` records; one directory per
  template) and ADR 0027's view change (no `boxes` or `instances`), on the spec example and
  the testkit pack, with `tools/migrate_r13.py`. FOUNDING P4 names LikeC4 again.
- **Time:** no modelling; the change was to the format and its checks.
- **Records:** the spec example went from 58 records to 56: four instance elements became
  four instance records, and the two template roots went. 14 elements became 10, and none
  has more than one parent. Still about 190 records per thousand lines, well over budget.
- **Couldn't say:** a template's own version. The `usgs_fdsn_event` template's root said
  `semver:2.0.0`, the API version it describes; with no root, nothing holds it. No check
  used it. If it's needed, a template gets a small manifest.
- **Findings:** the example's findings are unchanged in number and kind (12 warnings, 9
  info), so removing instance roots lost no check. M2 now points at the instance record,
  which is where a person would go to fix an incomplete instance.
- **Agent:** no MCP server yet.

## 2026-11-11: the MCP server, steps 1 and 2

- **What:** `pernocta mcp`, with the tools `get`, `list` (now with `query`) and `check`,
  every api.md §5 resource, and change notifications for both protocol eras (ADR 0028).
- **Time:** no modelling.
- **Records:** none written.
- **Couldn't say:** nothing in the format. In the SDK, version 2.3 speaks a protocol
  revision (2026-07-28) the plan didn't know: no `resources/subscribe`, no roots, and a
  session object per request. Each needed a small change to the plan, recorded in ADR 0028.
- **Findings:** none new. The server's text is the CLI's, so a tool result reads the same
  as a terminal.
- **Agent:** the server exists but no agent has used it yet. The first real use is the
  dogfooding of step 7; until then, nothing is known about which tools agents call.

## 2026-11-11: the MCP server, step 3

- **What:** the write tools `create`, `update`, `remove`, `use_template` and
  `new_requirement`, with the agent as actor and `proposed` as the default for its elements.
- **Time:** no modelling.
- **Records:** none written outside tests.
- **Couldn't say:** nothing. One gap closed: `use_template` had no way to set the
  lifecycle of what it creates, so an agent's instances would have been left unstated.
- **Findings:** none new.
- **Agent:** still unused by an agent. The tool descriptions carry examples of `fields`,
  which is where agents are likeliest to stumble; step 7 will show whether they do.

## 2026-11-11: the MCP server, step 4

- **What:** `context_for_change`: the API operation, `pernocta context`, and the tool.
- **Time:** no modelling.
- **Records:** none written.
- **Couldn't say:** nothing in the format. Requirements are linked rather than included,
  as decided; whether agents follow the links to read them is for step 7 to show.
- **Findings:** for the spec example's `sync`, the result is about 6,300 characters: one
  requirement, one invariant, four findings, three ports, three neighbours, one code
  location and three templates. The whole `context` view is about 29,000, near the default
  bound, so a view of a real system will be cut, and the order of what is kept will matter.
- **Agent:** not yet used by one.

## 2026-11-12: the MCP server, step 5

- **What:** the prompts `scope_change` and `review_drift`, each one message carrying the
  text of `context_for_change` or `check`.
- **Time:** no modelling.
- **Records:** none written.
- **Couldn't say:** nothing in the format. Prompt arguments are strings, so a scope of
  several references is split on spaces and commas rather than given as a list.
- **Findings:** `review_drift` on the whole spec example lists 27 findings: 5 D9 errors,
  all saying the Python grammar isn't fetched, then G6 and G9 warnings about what types
  may carry, and K findings about packs. None is drift in the sense of code that moved
  away from its structure. The prompt says some findings need nothing, but a review of a
  real project may spend most of its length on them. Whether to leave infos out by
  default is a question for real use.
- **Agent:** not yet used by one.

## 2026-11-12: the MCP server, step 6

- **What:** `pernocta init --mcp`: `.mcp.json` and a section for agents in `CLAUDE.md` or
  `AGENTS.md`, proposed as diffs, applied on confirmation, verified by starting the server,
  and removable with `--remove`.
- **Time:** no modelling.
- **Records:** none written.
- **Couldn't say:** nothing in the format. One thing pernocta can't know is how the host
  will find `pernocta`: in this repository it runs as `uv run pernocta`, which a committed
  `.mcp.json` can't assume of every machine. `init --mcp` writes `pernocta`, notes when it
  isn't on `PATH`, and keeps an entry a person has changed.
- **Findings:** none new.
- **Agent:** not yet used by one. Step 7 registers the server in this repository.

## 2026-11-13: pernocta models itself (ADR 0028 step 7)

- **What:** the first model of pernocta in `pernocta/`, written through the MCP server's
  tools by an agent, and the server registered in this repository.
- **Time:** one session, with the organization agreed beforehand.
- **Records:** 83 for 17,660 bound lines (4.7 per thousand): 24 elements, 28 ports, 14
  connections, 1 invariant, 3 views, 4 kinds and 9 types. Lines per element:

  | Element | Files | Lines | Non-blank |
  |---|---|---|---|
  | `core.api` | 12 | 3,332 | 2,851 |
  | `core.store` | 15 | 3,013 | 2,538 |
  | `core.registry` | 9 | 1,973 | 1,669 |
  | `mcp_server` | 4 | 1,516 | 1,314 |
  | `core.check` | 7 | 1,480 | 1,300 |
  | `core.types` | 5 | 1,003 | 838 |
  | `core.sets` | 8 | 941 | 734 |
  | `cli` | 1 | 915 | 778 |
  | `core.model` | 6 | 844 | 667 |
  | `core.code` | 5 | 631 | 490 |
  | `core.requirements` | 3 | 625 | 529 |
  | `core.authoring` | 2 | 420 | 358 |
  | `text` | 1 | 297 | 253 |
  | `core.packapi` | 2 | 252 | 205 |
  | `python_pack` | 3 | 237 | 196 |
  | `core.views` | 1 | 105 | 88 |
  | `core.problems` | 1 | 76 | 56 |

  `core` holds 14,695 lines, five sixths of the whole. pernocta can't report this itself
  yet; it was counted from the bindings by a script.
- **Couldn't say:**
  - **No description on elements, ports, connections or types,** which C4 asks of every
    element and relationship. The kinds declare `attrs.description` and `attrs.technology`
    typed `any` as a stand-in; ports and connections have nothing, so their names carry
    their meaning.
  - **No version scheme:** `version` and `language_version` need one from a pack, and
    none ships.
  - **No command adds a pack to `pernocta.toml`;** it was edited by hand.
- **Friction in the tools:**
  - **`affected_by` takes port IDs only,** where `from`, `to`, `parent` and an invariant's
    sets take paths. The first try with paths was refused.
  - **`create` makes an element `proposed` unless told otherwise,** with no way to say
    "not stated" but unsetting afterwards. The six elements around pernocta were made
    `proposed` and then unset.
  - **`path:` globs match build output:** `src/pernocta/store/**` bound the
    `__pycache__/*.pyc` files, which `context_for_change` then listed as code. The globs
    were narrowed to `*.py`. Whether path bindings should skip what git ignores is open.
  - **D4 misses two kinds of file:** the Python pack's own code, whose path
    (`packs/python/0.1.0/…`) isn't a module name, and an `__init__.py` with no
    definitions. Neither is reported as unbound.
- **Findings:** the invariant that the core never causes a frontend was violated at once
  (G10, definite): the core writes model files, and the MCP server's watcher refreshes on
  them. True, and intended, so the invariant now allows paths through `project_files`.
  Before this session, frontends imported findings from `store`. Re-exporting them from
  `api` made the rule "frontends import only `api`" true, ready for ADR 0030 to check.
- **Agent:** the records were written by an agent through `create` and `update` over
  stdio. The tool descriptions' examples were enough to write `fields` right the first
  time, but for `affected_by`. Claude Code itself loads the server from the next session.

## 2026-11-13: resolving step 7's friction

- **Done:** four of the six points the self-model raised. Under an hour, no records
  written.
  - **`affected_by` takes paths:** its inputs are resolved like every other reference
    (api.md §4.9). `unmodelled` stays as it is, and a non-port is refused by name.
  - **No `proposed` by default:** `create` and `use_template` leave `lifecycle_status`
    unstated unless given (ADR 0028, amended). `use_template` gained the argument over
    MCP.
  - **Globs skip what git ignores:** this applies to path bindings and to packs'
    `include` (record-format §2.5, ADR 0004). It asks `git ls-files --others --ignored
    --exclude-standard --directory`, prunes ignored directories from the walk, and never
    enters `.git`. It is a first measure: language packs naming their source files may
    replace it.
  - **Descriptions:** drafted as ADR 0033, proposed.
- **Left open:**
  - D4 missing the Python pack's own code, whose path isn't a module name;
  - a command to add a pack to `pernocta.toml`;
  - a version-scheme pack.
- **Found on the way:**
  - The write error said "is a element"; it now uses the right article.
  - `files.value` asked its getter on every call, so a load with 25 path bindings would
    have run git 25 times. It now asks once per key per load.
- **Measure:** none yet. This removes friction, not ceremony; the self-model's numbers
  are unchanged.

## 2026-11-13: descriptions (ADR 0033)

- **Done:**
  - **ADR 0033 accepted** with invariants and views added, and implemented as
    record-format revision 15.
  - **Where it reads:** `description` on elements, ports, connections, views, types and
    invariants. It is in `get`, `list` and its `query`, and `context_for_change` (the
    record, each port, each neighbour). The CLI takes `--description`, and `use_template`
    copies it.
  - **pernocta's own model** took it through 61 MCP `update` calls, with no findings
    added.
- **Couldn't say:** a description with paragraphs. Multi-line TOML strings would break
  the canonical form's line rules and the record locator, so a line break is written
  `\n` on one line.
- **Measure:**

  | Records | With a description | Of |
  |---|---|---|
  | Elements | 24 | 24 |
  | Ports | 13 | 28 |
  | Connections | 6 | 14 |
  | Types | 9 | 9 |
  | Views | 3 | 3 |
  | Invariants | 1 | 1 |

  - Ports and connections got one only where the name and type didn't already say it.
  - `context_for_change` on `pernocta.core.store` grew from 1,606 to 2,014 characters of
    text. Its JSON grew by 476 characters, on its ports and neighbours.
  - No count of records changed, so the ceremony number is unchanged.
- **Agent:** the descriptions moved from `attrs` by `update` with `set` and `unset` in one
  call. The kinds had to change after the elements; the other order would have left
  values for an attribute no kind declares.

## 2026-11-13: the plan reordered

- **What:** the order after the MCP server, changed by the project owner. It was
  structural diffs (ADR 0029), then two languages and the CI gate (ADR 0030), then the
  exporters (ADR 0027). It is now:
  1. `pernocta check --stats` (ADR 0031 §2);
  2. the LikeC4 exporter, then the Mermaid one (ADR 0027);
  3. structural diffs (ADR 0029);
  4. the replay harness (ADR 0031 §3);
  5. ADR 0030.
- **Why:**
  - **Diffs depend on the exporters:** two of a diff's four formats are exports, the
    Markdown comment with its Mermaid flowchart and the LikeC4 workspace with diff tags.
    Built first, diffs would ship with JSON and text only.
  - **`--stats` comes first:** every entry here reports records per thousand lines of
    bound code, and so far that number has been worked out by hand.
  - **The replay harness comes before ADR 0030:** D2 and D3's noise is to be measured
    before their defaults are set. pernocta's own history from the dogfooding commit
    (`ec7302b`) is its first subject, so it gains from waiting.
- **Time, records:** none; no modelling.

## 2026-11-13: `pernocta check --stats` (ADR 0031 §2)

- **Done:** `check --stats` in the API, the CLI and the MCP tool: records by type,
  elements bound and planned, unmapped files, lines of bound code, and records per
  thousand lines. About an hour, no records written.
- **Records:** pernocta's own model, the first number from the tool:

  | Measure | Value |
  |---|---|
  | Records | 83: 25 elements, 27 ports, 14 connections, 1 invariant, 3 views, 4 kinds, 9 types |
  | Elements | 25: 17 bound, 6 planned, 2 parents |
  | Unmapped files | 0 |
  | Bound code | 17,966 lines in 86 files |
  | Records per thousand lines | 4.6 |

  Within the budget for a model with ports and connections on its boundaries (15), above
  a coarse one's (3). Counted by hand from the globs, the bound lines agree.
- **Couldn't say:** the 6 planned elements are not planned. They are the things outside
  pernocta: the person, the agent host, the packs directory, the project's files, the
  grammars and the source code. P9's "planned" is derived from having no binding, and
  nothing in the model says an element stands for something outside the system. Nothing
  is changed for it yet; if it keeps misleading, it is a question for an ADR.
- **Also:** lines are physical lines, comments and blank lines included, since the core
  doesn't know the language. The number is comparable within a language more than across
  languages.

## 2026-11-13: external elements

- **Done:** the 6 elements outside pernocta (the person, the agent host, the packs
  directory, the project's files, the grammars, the source code) have
  `attrs.external = true`, declared by `custom.person`, `custom.container` and
  `custom.software_system`, through 9 MCP `update` calls. None had a `lifecycle_status`;
  an external thing's lifecycle, if given, is a user's or a collaborator's view, not the
  developer's. `check --stats` counts external elements apart, never as planned.
- **Attributes first** (project owner): a property in its early stages is added as an
  attribute. Promoting it to a field of its own is the step that settles its behaviour.
  `external` is the first: the core reads `attrs.external = true` under whichever kind
  declares it, and nothing more.
- **Records:** 83, unchanged; `--stats` now says 17 bound, 0 planned, 6 external.

## 2026-11-13: the LikeC4 exporter (ADR 0027 §1)

- **Done:** `pernocta export likec4` and the API's `export`. pernocta's own model gained
  `pernocta.core.export`, through one MCP `create`. Its export is 445 lines of LikeC4, and
  LikeC4 1.60.0 accepts it, layout included. About three hours, most of it learning what
  LikeC4 accepts.
- **Records:** 84 (26 elements, 18 bound, 6 external), 4.5 per thousand lines.
- **Couldn't say:**
  - **pernocta's element `views` has a name LikeC4 refuses** (`model` is a keyword it
    accepts). Of 146 keywords, 65 can't be a name or a metadata key, so a
    trailing `_` escapes 53 lowercase words. LikeC4's validator caught an attribute named
    `size` in the tests: the validation test earned its place on its first run.
  - **Relations take one kind,** so `data` and `trigger` together become `data_trigger`.
    Nine of pernocta's fourteen connections carry both.
  - **A type can be long:** the spec example's inline JSON schema made a 201-character
    relation title. Titles are cut at 60 characters, with the whole type in `metadata`.
- **What the pictures show:** LikeC4 lifts relations to the ancestors a view shows. The
  `containers` view draws `cli → core` and `mcp_server → core` from connections that end at
  `core.api`, which is what C4 would draw by hand. External elements are muted.
- **Noise:** every bound element carries `#implementation`, since all of pernocta's do. A
  tag only says something when the statuses differ.
- **Not measured yet:** whether a person reads the LikeC4 picture before the model files,
  and how often a port-level picture is missed (ADR 0027's risk). Both need use.

## 2026-11-13: `pernocta export likec4 --serve`

- **Done:** one command exports, runs LikeC4's dev server on the export and exports again
  as the model changes (project owner: starting the server by hand each time was a chore).
  pernocta's model gained the external `likec4` element, a port on `pernocta.cli`, a
  connection and the type `custom.likec4_workspace`, through 7 MCP calls. About an hour
  and a half.
- **Records:** 89, 4.8 per thousand lines; 7 elements external.
- **Found on the way:**
  - `Session.watch` dropped a change made between a caller's last load and the start of
    watching: the export, then the watch, missed an edit in between. It now yields that
    change first.
  - Stopping the server needs its own process group (npx starts LikeC4 as a child), and
    so it needs pernocta to stop it on SIGTERM and SIGHUP as well as Ctrl-C. The first
    version left the server running after a `kill`.
  - An untyped connection between two untyped ports is G9, "may carry values the port
    doesn't accept". Typing both ends was one more record. Whether G9 should stay quiet
    when neither end says anything is a question for the log to keep.

## 2026-11-13: what the LikeC4 picture says, and pernocta's dependency graph

- **Done** (project owner's decisions, ADR 0027 and 0029):
  - **Colour means findings:** yellow, orange and red; `external` is muted. A diff will
    take a dotted border with partial opacity. Lifecycle lost its dashed border: a border
    alone is too faint to tell anything apart.
  - **Arrowheads say kinds:** filled for `trigger`, hollow for `data` alone, open for
    `requires`. Two opposite connections of one type are one `<->` relation, with a head
    at each end.
  - **Names, findings, stats:** `custom.` is dropped from shown names. Findings are in
    `metadata`, and every view's description carries the stats and all findings. Kind
    icons are copied into the export.
  - **`requires`:** the kind joined the core vocabulary ahead of ADR 0030 (record-format
    revision 16). pernocta's model gained its dependency graph, lifted from imports: 62
    connections and 32 ports, through one batch of 94 MCP `create` calls written by a
    script.
- **Records:** 183, 9.6 per thousand lines (from 89 and 4.7). Dependencies are now half the
  model. The project owner set the budget aside for this: the right range isn't known yet.
- **Found on the way:**
  - **LikeC4 doesn't merge opposites:** it draws two edges for opposite relations
    unless told otherwise. pernocta's model has two such pairs of one type
    (`store`/`project_files`, `code`/`grammars`). In both, one direction is
    `data` + `trigger` and the other `data`, so a merge that required equal kinds would
    have merged neither.
  - **Lifting imports by hand isn't by hand:** it took a script over the AST. That script
    is ADR 0030 §2 and §4 in miniature. Until those land, nothing notices when an import
    is added or dropped.
  - **The graph shows three cycles:** `store`/`registry`, `code`/`registry`, and
    `store`/`requirements` (broken at load by imports inside functions). It also shows
    `text` importing `pernocta.check` past the API. None of these was visible in the
    model before.
  - **The `core` view is dense:** 22 nodes and 62 edges. Whether a view should choose the
    connection kinds it draws (dependencies, or flows) is a question for use to answer.

## 2026-11-16: vertical slices, proposed (ADR 0034)

- **Done:** ADR 0034, proposed, for the project owner's review: vertical slices as the
  first-class architecture, a git-like command line first and MCP second, features as a
  requirement satisfied by one slice, measures of interconnectedness, and pernocta not
  selecting tests. pernocta's intended slices are modelled as `proposed`, through about 85 MCP
  calls written by a script:
  - a kind, `custom.slice`;
  - `pernocta.features` with twelve slices: nine for what exists today, and `status`,
    `diff` and `log` to come;
  - two ports per slice;
  - 30 `requires` connections: each slice to `core.api`, the command line to all twelve,
    the MCP server to six;
  - the invariant "slices never require slices";
  - a `slices` view.
- **Records:** 253 (from 183), 13.3 per thousand lines. The slices are planned: they bind
  nothing until the outer ring is refactored (ADR 0034 §9, step 3).
- **Found on the way:**
  - **The independence rule takes two tries to state.** `no_path` from every slice to
    every slice reported G10 at once: a path through a slice, from its `provides` port to
    its own `requires` port, starts and ends in the set. Listing the slices' `requires`
    ports as `from` and their `provides` ports as `to` states the rule exactly, but only
    because each slice has exactly those two ports. Like listing the slices, it has to be
    written again for every new slice: the case for an invariant over a kind (ADR 0034
    §3).
  - **A dependency on "the kernel" has no element to land on.** A port on `core` itself
    drew S7 (a parent's port not delegated to a child), so the slices require
    `core.api:provides`, the `Session` that stays in the kernel. Whether a parent may own a
    `requires` port as itself is a question for the refactor.
  - **Two ports per element for one kind of edge is ceremony.** Every slice needs a
    `requires` and a `provides` port of type `nothing` before it can depend on anything:
    24 of this session's 70 new records. A command could make them when a `requires`
    connection is first written.
  - **`update` takes `set`, not `fields`,** unlike `create`. The script used `fields` and
    stopped there.
  - **The existing elements still describe today's code.** `cli` and `mcp_server` become
    hosts, and `core.api`, `core.export`, `core.authoring` and `text` shrink or move, only
    in the refactor. Until then the model shows both the code as it is and the slices as
    proposed: P9's planned state, which the view reads as intended.
- **Revised on review (project owner):**
  - **Two layers:** slices sit in layers, interfaces (the command line, the MCP server) and
    operations, with the API between them. "Slices never require slices" holds among
    siblings only.
  - **Self-registration:** slices register themselves, so adding or removing a feature
    changes nothing else.
  - **Invariants over element kinds** are planned.
  - **Features stay open.**

  The model above still shows the first shape: the command line and the MCP server
  require each slice, and `cli` requires `mcp_server`, a sibling dependency the revised
  ADR removes. It is re-cut once the ADR is reviewed.

## 2026-11-16: ADR 0034 accepted; slices in two layers, and invariants over kinds

- **Done:**
  - **ADR 0034 accepted**, with FOUNDING §1, P6 and §5, CLAUDE.md, and the headers of the
    ADRs it amends.
  - **Step 2:** the model re-cut into `interfaces` (`cli`, `mcp`) and `operations`
    (thirteen slices, `mcp_registration` added). The 18 connections from the interfaces to
    the slices were removed, and a kind `custom.layer` added. 25 MCP calls.
  - **Step 3:** invariants select elements by kind (`kind:custom.slice`, record-format
    revision 17), and a `no_path` path back to the same member no longer counts. pernocta's
    slice invariant is now one line that covers slices added later.
- **Records:** 241 (from 253), 12.6 per thousand lines.
- **Found on the way:**
  - **The rule caught the one sibling dependency at once:** `cli` requires `mcp`, an
    error now, and the work item for step 4.
  - **Membership is definite only.** An element whose kinds are unstated, or only may
    include the kind, isn't selected, so an invariant over a kind says nothing about
    elements nobody has classified. Whether that should be a possible member, and a
    warning, waits for a model where it matters.
  - **A kind selection in a template** selects the whole model's elements once copied, not
    the instance's. No template uses one yet.

## 2026-11-16: registration and dispatch (ADR 0034, step 4)

- **Done:**
  - **`pernocta.api.operations`:** `Operation`, `Param`, `Terminal`, `Agent`, argument
    checks, discovery of `pernocta.operations`, and dispatch.
  - **Both interfaces present what is registered.**
  - **`format` is the first operation slice.**
  - **Tests:** a sample package of one slice, presented by both interfaces.
  - **The model:** the `format` slice is bound to its directory, as `implementation`.
- **Records:** 241, 12.4 per thousand lines.
- **Found on the way:**
  - **Registering by declaring, not by calling:** a module-level `OPERATIONS` that
    discovery collects keeps registration free of import order, and lets tests discover a
    package of their own. A `register()` filling a global would have needed both undone in
    every test.
  - **The text needs no interface.** One `lines` per operation serves the command line's
    output and the MCP server's text content; only the first line's bold, in `show` and
    `context`, is the command line's own, and will have to become data or go.
  - **Output schemas need the registration's own schemas,** not only the API's table: the
    first test of a tool from a test package failed on exactly that.
  - **A hand-written command and a registered one can't share a name.** That is checked
    at start, so moving an operation means deleting its hand-written command in the same
    change.

## 2026-11-16: the entry point, and `pernocta mcp register` (ADR 0034, step 4)

- **Done:**
  - **`pernocta.main`:** the program's entry point.
  - **`mcp_registration`:** a slice with `pernocta mcp register`, replacing `init --mcp`.
  - **`Invocation`:** operations get one, for those that need no project.
  - **The model:** the entry point is in it, and the sibling dependency is gone. `check`
    reports no findings.
- **Records:** 246, 12.5 per thousand lines.
- **Found on the way:**
  - **A flag on one command was a dependency between two slices.** `init --mcp` made
    `init` know about MCP; the invariant over slices found it once it could be stated.
  - **Confirmation was interface behaviour,** asking at a terminal. Making the dry run
    the default and `--yes` the confirmation needs nothing from the interfaces, and is
    what an agent would do anyway.
  - **Click decides `no_args_is_help` when a group is created,** so making an existing
    group serve when bare needed both flags set. The first try printed help instead of
    serving, and the registration test's verify step caught it.
  - **The driver stops at the first error,** and a rerun of the whole batch created a
    second `main`. S3 and D8 reported it at once, and it was removed. Batches that stop
    partway want to be resumable, or idempotent: `apply` (ADR 0029) should say how far
    it got.

## 2026-11-16: every operation in a slice (ADR 0034, step 4)

- **Done:**
  - **Nine more slices:** `init`, `packs`, `new_requirement`, `check`, `show`, `context`,
    `export_likec4` and `authoring` join `format` and `mcp_registration`.
  - **Hand-written commands and tools deleted:** the command line and the MCP server
    present only what is registered.
  - **Every slice is bound in the model.** `check` reports no findings.
- **Records:** 250, 12.5 per thousand lines. Three slices are planned: `status`, `diff`
  and `log`.
- **Found on the way:**
  - **Each move asked registration for one more piece of data:** stderr notes, option
    names, flags for an `enum`, headlines, group help, `say`. Each was small, and each is
    used by more than one slice already, except `say`.
  - **The CLI and the MCP tools never had the same shape for authoring,** so one slice
    registering twice, once per interface, was simpler than one registration made to fit
    both.
  - **A missing required flag** first said "port_add needs direction", the operation's
    own name and parameter. The presenter now names the flags.
  - **The deletion test found a generated file** that lists every slice: the committed
    API schema. Tests that build fixtures with another slice's command (`pack lock`) are
    the other dependency between slices that the code's imports don't show.
  - **D4 caught each new slice before its binding:** "no element binds" on its files,
    which is the drift report doing its job during a refactor.

## 2026-11-16: the API schema not committed (ADR 0034, step 4)

- **Done:** the API's result schema is no longer a committed file. `definitions()` is
  cached once per process and read only; `python -m pernocta.api.schemas` prints the
  schema; the test checks it is a valid schema, and the sdist no longer ships it.
- **Found on the way:**
  - **A generated file that lists every slice** is a list of features by another name.
    It was the one thing the deletion test broke outside the deleted slice.
  - **Review loses a diff of result shapes.** Comparing a release with the last one
    published is the publishing mechanism's job, which is not designed yet.

## 2026-11-17: each slice owns its work (ADR 0034, step 4)

- **Done:**
  - **Work, text, results and prompts moved into their slices.** `Session` went from 987
    lines to 211, and `pernocta.text` from 321 to 65.
  - **Prompts are registered,** like operations.
  - **The LikeC4 exporter is in its slice.** `core.export` is removed from the model.
- **Records:** 246, 12.1 per thousand lines. No findings.
- **Found on the way:**
  - **"Shared means core" decided every hard case.** `get` and `list` (the resources read
    them), `init` (`mcp register` creates projects), scope and code locations (`check`
    and `context`), the write transaction. Nothing needed judgement beyond asking who
    else calls it.
  - **ADR 0034 §4 said resources read through `show`;** the code says they read the core.
    The first divergence of the code from the ADR, recorded there for a decision.
  - **The deletion test now passes for every slice** in the source: type-checks and both
    interfaces start. The tests don't: `authoring` is the fixture for nine other test
    files.
  - **The model now under-declares.** Moving work out of `Session` turned one dependency
    (`core.api`) into several per slice (`store`, `model`, `registry`, …). Only
    `export_likec4`'s are declared. Step 6's extracted imports are the way to see them,
    not more edges by hand.
  - **Rewriting about 220 test calls was mechanical,** because the slice functions kept the
    methods' signatures with the session first. pyright's errors located every call.

## 2026-11-17: tests by slice (ADR 0034, step 4)

- **Done:**
  - **Layout:** 50 test files laid out in `kernel/`, `api/`, `interfaces/<cli|mcp>/`,
    `operations/<slice>/` and `system/`.
  - **`pytest -S <names>`** runs the named slices' tests.
  - **The deletion test for tests:** with any one operation slice and its tests deleted,
    the rest pass.
- **Found on the way:**
  - **The largest test files mixed slices.** `test_api`, `test_cli` and `test_mcp` were
    organised by layer, each with tests of four or five operations; with
    `test_requirements`, they became 20 files. Moving functions by AST, with the helpers
    each used, kept it mechanical.
  - **A writer for fixtures was small** (`tests/support/records.py`, about 100 lines):
    the kernel already had `authoring.build` and `put` and the store's `save`. The
    authoring slice's own checks (names, contexts, views) are what setting up doesn't need.
  - **The interfaces' tests leaned on real operations** for generic behaviour (errors,
    help, a project that can't load). Sample operations made them independent, at the cost
    of a `package` argument to the MCP server, which the CLI already had through `present`.
  - **Interface tests had hard-coded lists of every tool and command.** Those are system
    facts; they moved to `system/test_offered.py`, and the interfaces now check
    "everything registered is presented".
  - **Tests are a package now** (`tests/__init__.py`): slices have files of the same name
    (`test_cli.py`, `test_mcp.py`), and `from conftest import` became
    `from tests.support import`.

## 2026-11-17: MCP resources in their slices (ADR 0034, step 4)

- **Done:** `Resource` registration; `show` registers 12 resources and `check` the
  findings; the MCP server names none. Interface tests use sample resources.
- **Found on the way:**
  - **Which slice owns a resource was answered by where its URI comes from.** `get`
    already links to icons and requirements, so they are `show`'s. A slice of resources
    alone would have owned reads that two slices already had.
  - **The server knew which record types are listed** (it notified a list change on a new
    requirement or view). Comparing the listed URIs before and after a revision removed
    that knowledge, at the cost of one listing per revision.
  - **A URI is a dependency too.** `context` links to `pernocta://requirement/…`, which
    only `show` answers. Imports don't show it, the model doesn't declare it, and rule 1
    would forbid it as a `requires`. Asks for a decision: a new connection kind, or an
    exception for a fundamental slice.

## 2026-11-17: links by URI (ADR 0034, step 4)

- **Done:**
  - **One function builds every resource URI** (`pernocta.api.uris.uri`).
  - **`custom.links`, a project connection kind,** has two edges into `show:resources`.
- **Records:** 252.
- **Found on the way:**
  - **The core links to a slice, not only `context`:** `get` hands out requirement and
    icon URIs. Treating the scheme as the core's makes that a reference, not a layering
    inversion. The link edge records who answers it.
  - **A connection kind is what it took to say "not a dependency".** The relation needed no
    new record type and no exception to rule 1: a kind of the project's own, in its own
    graph. `context_for_change` on `show` now lists what links to it.
  - **`CheckResult` followed the findings resource into `check`,** with `Stats` and both
    schemas. Once the reason for keeping it in the core was gone, nothing else held it
    there; only the samples testing a name clash borrowed it.

## 2026-11-17: versions (ADR 0035, before step 5)

- **Done:** ADR 0035, accepted and applied. Three semver versions: the format (`0.17.0`), in
  every file as `format` and read exactly; the core API (`"api": "0.1.0"` in every result);
  the pack API (`[code] api = "0.0.0"`). The rules for older revisions are gone.
- **Records:** 252, and every model file one key longer.
- **Measures** (ADR 0035): the revision-specific load rules removed were 4 (retired fields,
  retired files, flat templates, `[plugins]`), about 35 lines of code and 3 test cases, against
  one 20-line module. The migration script did only what the version needed.
- **Found on the way:**
  - **Planning `diff` asked for it.** Step 5 reads the model at older git revisions, and
    revision 17 had changed what `no_path` means with no field to show it. A file's version
    is what lets a diff say "this side can't be read" instead of misreading it.
  - **Most of the work was tests,** not code: about 150 tests wrote files inline or
    expected line numbers. A shared `PREAMBLE` in `tests/support` means the next format
    change edits one line there, though expected line numbers still move.
  - **The running MCP server held the old code,** and refused the migrated project
    (`format` must be an integer) until restarted. The store's binding was updated through
    the command line's `element edit` instead, the same operation. A server that reports
    "this project's format is newer than mine" would say what to do; today it says the
    file is wrong.

## 2026-11-17: the project at a git revision (ADR 0034, step 5)

- **Done:** `pernocta.gittree` and `files.from_tree`; `Session.at(rev)`; `<ref>@<rev>` for
  `get`, so `pernocta show quakelog.sync@HEAD~1` and the MCP `get` tool read a record as it
  was. 10 new tests, among them one with the packs directory inside the repository.
- **Records:** 257: `git_history`, its two ports and two connections.
- **Found on the way:**
  - **The files layer paid off:** every read of a load already went through `files.py`,
    so the git source changed no loader, check or index. Only `ignored()`, which asks git
    about the working tree, needed to know.
  - **Reading a record is not only loading:** `get` resolves `path:` bindings by walking
    the directory, so the commit has to stay the source while the read runs, not only
    while the project loads. `Session.at` is a context manager for that reason.
  - **A local variable named `files`** shadowed the module inside the new closure in
    `code_locations`; ruff's unused-import warning caught it.
  - **The running MCP server held the old code** again, so the model was changed through
    the command line. A server that notices its own code changed would remove this step.

## 2026-11-17: two states compared, and coupling (ADR 0034, step 5)

- **Done:** `pernocta.api.compare` (records with field changes, lifecycle, findings,
  coupling), used by revisions and writes too; `pernocta.metrics` (propagation cost and
  cycles along `requires`); coupling in `check --stats`; a commit without the project as a
  state. 9 new tests.
- **Records:** 263: `pernocta.core.metrics`, its two ports and three `requires` edges.
- **Measures** (ADR 0034 §7), pernocta's declared graph: propagation cost 27.3% over 36
  elements and 83 edges; 1 cycle, `store` → `registry` → `code` → `requirements`.
- **Found on the way:**
  - **The first measure found the known cycle at once.** ADR 0034 §4 named it by reading;
    `check --stats` now names it by computing, and `diff` will say when a change breaks it.
  - **Externals had to leave the graph,** or `requires` edges to the packs directory or
    the grammar cache would count as coupling of the system. `attrs.external` decides it,
    the attribute's second reader after `check --stats`.
  - **Two comparisons existed** (revisions, writes' findings), and a third was coming. They
    are one now; the one change in behaviour is that a requirement whose generated block
    alone changed is no longer listed as changed by a revision.
  - **Cycle members are sorted by ID,** so a cycle reads in an order a person didn't
    choose. Sorting by path would read better and stay deterministic; left for the text of
    `status` and `diff` to decide.

## 2026-11-17: the comparison's code parts (ADR 0034, step 5)

- **Done:** `pernocta.api.states` (a project with its code's digests) and
  `Session.state(rev)`; scope, bindings, requirement coverage and invariants in
  `pernocta.api.compare`. ADR 0029 §2's parts are all there. 5 new tests.
- **Records:** 263; nothing new, since the states module is `core.api`'s.
- **Found on the way:**
  - **The agreed plan used git for changed files; digests replaced it.** Reading the code
    for the digests already gives every file's content, so git would have answered a
    question already answered, and couldn't answer it for a proposal.
  - **A state has to be read while it is current.** Comparing a project loaded earlier
    with code read later would be wrong without saying so; `Session.state` reads both at
    once, and a `State` is data afterwards.
  - **Run on this repository, the comparison found its own change:** `core.api` in scope,
    in the four files the part touched, and nothing else. Tests aren't included by the
    Python pack, so they are neither scope nor unmapped; whether they should be is ADR
    0032's question.
  - **The MCP server, restarted, answered with coupling at once;** the model needed no
    change through it this time.

## 2026-11-17: `pernocta status` (ADR 0034, step 5)

- **Done:** the `status` slice: the working tree against `HEAD`, text and JSON. 3 new tests.
- **Records:** 263; `pernocta.operations.status` went from `proposed` to `implementation`.
- **Measures:** ADR 0034's rule-3 test held for the first slice added after step 4: no
  file outside the slice and its tests changed but the system test's command list and the
  model.
- **Found on the way:**
  - **`status` reported itself first:** three unmapped files with D4 findings, then, once
    bound, one record change and a lifecycle change. That is the review loop ADR 0029 §5
    describes, run on pernocta.
  - **A sibling's text can't be reused,** so coupling is printed twice, differently: once
    as a state (`check --stats`) and once as a change (`status`). If `diff` needs the same
    lines as `status`, they move to the core, which is rule 1's answer.
  - **`status` from a project before its first commit exits 2.** Not yet worth an empty
    base; noted for the log to ask.
  - **Whether `status` is run before commits** (ADR 0034's measure) can only be logged from
    here on.

## 2026-11-17: `pernocta diff` (ADR 0034, step 5)

- **Done:** the `diff` slice, on the command line and as an MCP tool; the comparison's text
  in `pernocta.text`, shared with `status`. 3 new tests.
- **Records:** 265; `pernocta.operations.diff` implemented and bound, and two `requires`
  edges, `status` and `diff` to `pernocta.text`.
- **Measures:** rule 3 held for the slice itself; sharing text with `status` touched three
  files outside it, which rule 1 asks for.
- **Found on the way:**
  - **`diff` on this repository, before its own binding,** listed its three files as
    unmapped, and the files the shared text moved through as code changed: `status`,
    `core.api` and `pernocta.text`. Read from the structure, the change was what it was
    meant to be.
  - **Ordering:** code changed is listed by element ID, so `pernocta.operations.status`
    came before `pernocta.core.api`. Paths would read better in text, as cycles already do.
  - **Whether agents call `diff` after editing,** and whether their out-of-scope edits fall
    (ADR 0029's measure), can be logged from here on, through the MCP tool.

## 2026-11-17: `pernocta log` (ADR 0034, step 5)

- **Done:** the `log` slice; `gittree.history` and `gittree.Objects`;
  `requirements.parts`. 7 new tests. docs/TODO.md started, for what the project owner
  wants to come back to: the command line's syntax first.
- **Records:** 265; `pernocta.operations.log` implemented and bound. No element of pernocta
  is planned any more.
- **Found on the way:**
  - **Reading tables, not projects, made old history free:** `log` lists commits from
    before ADR 0035, which `diff` can't load. The two answer different questions, and the
    cheaper one turned out the more robust.
  - **IDs alone don't read:** the first text named records by ID; looking each up in the
    working tree gives the path where the record still exists, at no cost.
  - **File-level code history is coarse:** `log pernocta.core.store` lists every commit
    that touched a store file, though most changed other definitions in it. Precise
    matching by definition would parse at every commit; not until the friction log asks.
  - **Markdown for `diff` was put aside** by the project owner, with the command line's
    syntax to revisit (docs/TODO.md).

## 2026-11-17: import edges (ADR 0034, step 6)

- **Done:** format 0.18.0 (`edges`, `grammars`) and pack API 0.1.0; `EdgeScheme` and
  `Import`; imports in the code index; Python imports; a TypeScript pack with bindings and
  imports. 16 new tests.
- **Records:** 272: `typescript_pack`, its three ports and three connections.
- **Found on the way:**
  - **One field couldn't hold TypeScript:** a domain declared one grammar, and TypeScript
    needs two. A capability had to be added anyway, so `grammars` came in the same version.
    ADR 0035's rule cost one migration script for both.
  - **Targets as guesses, resolved by the project,** kept each pack's work per file: a
    pack can't know whether `from a.b import c` names a module or a name, and doesn't have
    to. The fallback to the module catches re-exports, which syntax can't follow.
  - **On pernocta:** 1,817 imports; the phases match the hand-lifted connections' idea of
    `load`, `run` and `build`. Pack code under `packs/` is outside the Python source roots,
    so its imports are unknown; that is right for a pack, which is its own project.
  - **A grammar version gap:** `export type * from` (TypeScript 5) is a syntax error for
    the grammar the tests use. A pack can't do better than its grammar; worth a look at the
    language pack's grammar, which `pack fetch` gives users.
  - **The MCP server held the old format** again after 0.18.0. The model was changed
    through the command line. A server that reloads its code, or at least says its format
    is older than the project's, keeps coming up.

## 2026-11-17: lifting, D2, D3 and D10 (ADR 0034, step 6)

- **Done:** ADR 0030 amended (`asserted` an attribute, D10 its own finding, project owner);
  `pernocta.code.ownership` out of the binding check; `pernocta.code.lifting`; D2, D3 and
  D10 in `pernocta.check.edges`; D10 in invariants' status. 12 new tests.
- **Records:** 256: two hand-lifted connections removed, `text` → `check` and `core.api`
  → `views`, which D3 found the code no longer has; the layer connection and its two
  ports, and `core.api` → `core.sets`, added; the slices' 18 connections into the core
  removed.
- **Found on the way:**
  - **The hand-lifted graph was nearly right:** of 86 `requires` edges, D3 found two
    stale. Hand lifting goes stale within days; extraction doesn't.
  - **27 D2, all one shape:** slices importing the kernel, which ADR 0034 §6 allows and the
    model declares only as `requires` on `core.api`. One message per pair of elements
    reads well; 27 of them say one thing. Whether intent is one connection between the
    layers (operations → core, which covers every slice by the ancestor rule) or one per
    slice is the project owner's call, and the first test of D2's noise (ADR 0031).
  - **"Which graph" was the hard part of D10:** element-level paths over-report, since a
    path may enter an element through one file and leave through another. Places
    (element, file) and a file loaded whole gave the error/warning line import-linter
    draws, without the core knowing Python.
  - **Fast enough:** `check` on pernocta, 1,817 imports, takes about 1.6 s with them.
  - **The MCP server held format 0.17.0** a third time; the model changed through `unlink`.
  - **One connection between the layers cleared 26 D2s** (project owner's choice): the
    ancestor rule made intent cheap to state. Its ports, owned by the parents, are S7
    (info), "not yet delegated to a child", which reads oddly for a port meant for every
    child; worth watching if layer-level intent becomes common. Records: 274.
  - **Then the 18 slice connections into the core went** (project owner), leaving 256
    records and no warnings. Declared coupling fell from 26.9% to 20.2%: the metric counts
    the parents' edge, not the children it stands for. Layer-level intent and coupling
    over the declared graph disagree; the extracted graph won't.

## 2026-11-17: measures of interconnectedness (ADR 0034, step 6 done)

- **Done:** coupling over the lifted imports; edges between siblings, by parent, over both
  graphs; the D2 count; all three in `check --stats`, `status` and `diff`. 4 new tests.
- **Records:** 256, unchanged.
- **Found on the way:**
  - **The two graphs now disagree in numbers, as they should:** 20.2% declared against
    25.4% extracted. The difference is the layer connection, one declared edge for 41
    lifted ones; the extracted figure is the one to watch.
  - **"Sibling slices" needed a word the core doesn't have:** a layer is pernocta's own
    kind. Counting every parent's sibling edges answered the question without new
    semantics: the layers show none, the core shows its 51. If a project wants only its
    layers' counted, that is the friction-log entry that would ask for a core notion of
    layer.
  - **Top-level elements are siblings** of one another, so a test project of two
    top-level elements reports one sibling edge. Correct, and a little surprising.

## 2026-11-20: one glossary, and ADRs 0036 to 0039 (no slice step)

- **Done:** discussions on 2026-11-18 and 2026-11-20, without a slice step.
  - **ADR 0036 accepted:** one glossary; structure-format's SF1–SF4 and
    partial-knowledge's PK1–PK4; ADR 0032's findings renumbered D11 and D12; D3 renamed
    *unsupported connection*; *relation* only in its mathematical sense; FOUNDING §7
    replaced by a pointer.
  - **Proposed:** ADR 0037 (templates for architectures: repeated parts, closed parents,
    order, and seven primitives), ADR 0038 (guided `init` as graded, interactive pattern
    matching) and ADR 0039 (APIs as types, and summary connections between parents).
  - The research note composes each of its 61 architectures from the seven primitives.
  - Six passages in record-format, structure-format and types that predated `requires`
    fixed: they made a dependency a `data` connection from the provider to the
    dependant. And types §4 called an uncovered import info, where D2 is a warning.
- **Time:** about two minutes on the model.
- **Records:** 256, unchanged; 10.7 per thousand lines. `pernocta.operations` was still
  `proposed`, four days after step 4 put its slices in `src/pernocta/operations/`. It is
  now `implementation`, with its description brought up to date.
- **Couldn't say:**
  - **pernocta's two layers as two instances of one template** (project owner,
    2026-11-18). A template record has exactly one image in an instance (M1), so "any
    number of slices, none requiring another" stays a model invariant over the kind
    `custom.slice`. ADR 0037 §1–§3.
  - **One connection between the layers that stands for every slice:** its ports are
    still S7, "not yet delegated to a child". ADR 0039 §1.
- **Found on the way:**
  - **Codes with two meanings:** K1–K4 and S1–S4 were rules and findings at once, and D10
    had been given twice, by ADR 0032 and by step 6. The project owner couldn't tell what
    K3 meant. A test now checks the glossary's findings against record-format §6, and
    codes that proposed ADRs plan are reserved in the glossary.
  - **Nothing flagged an element left `proposed`** once its code existed. The same holds
    for `pernocta.interfaces`, whose intended home, `src/pernocta/interfaces/`, doesn't
    exist yet: its code is still in `cli/` and `mcpserver/` (ADR 0034 §4). A parent that
    is `proposed` while all its children are `implementation` could be a finding, if
    this happens again.
  - **Specs fall behind ADRs:** ADR 0030 changed what a dependency is on 2026-11-10, and
    three specs kept the old reading until someone read them.
- **Findings:** the same two S7 infos on the layer connection's ports, and nothing else.
- **Agent:** `context_for_change`, `list` and `update` over MCP, for the one element.
