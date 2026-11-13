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
