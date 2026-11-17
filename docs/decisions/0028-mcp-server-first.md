# ADR 0028: The MCP server is the next deliverable, and pernocta models itself

**Status:** accepted (2026-11-10, project owner, who set the priority on 2026-10-30).
**Amended:** 2026-11-16 by [ADR 0034](0034-vertical-slices-cli-first.md): the command line is the
primary interface and the MCP server the second; the order of work is ADR 0034 §9's. `init --mcp`
(§3) is now `pernocta mcp register`, without the prompt: a dry run unless `--yes`.
**Amends:** [phase 2](../phases/phase-2-engine-cli-mcp.md) (its MCP milestone M2.3 moves
first); [phase 3](../phases/phase-3-gui.md) (the MCP server no longer waits for the GUI);
core-architecture §6a (the slice order).

## Context

FOUNDING P6: the API is the product and the MCP server is the primary interface. FOUNDING
§1: the purpose is a developer and an agent seeing, discussing and changing a codebase at
the level of intent and structure. Three weeks in, the core API (version 0) has sessions,
`get`, `list`, `check`, `create`, `update`, `remove`, `use_template`, `new_requirement`,
revisions and watching, and no agent can call any of it. Phase 3 placed the MCP server
after the GUI; [ADR 0027](0027-exported-diagrams-gui-paused.md) pauses the GUI.

pernocta's own repository, about 19,000 lines of Python written largely by an agent, has
no `pernocta/` directory. Phase 2 planned dogfooding "from week 6". The project is past
that, and dogfooding is the cheapest usage data there is.

## Decision

### 1. `pernocta mcp` ships next

- **Transport:** stdio, using the official Python MCP SDK (`mcp`, P4). One long-lived
  session per server process, with the cache and revisions of phase 3 steps 3b and 3c.
- **Tool count stays small.** Agents choose worse from long tool lists. Each tool is one API
  operation, with the API's JSON and an output schema generated from the result types
  (`pernocta.api.schemas`), so MCP output schemas cannot drift from the API.

| Tool | API operation | Notes |
|---|---|---|
| `get` | `get` | Any reference, with neighbourhood depth |
| `list` | `list` | With a text filter over names, titles and descriptions; a full-text `search` waits for the working store |
| `check` | `check` | Findings, filtered as the CLI filters |
| `context_for_change` | new, api.md §4.16 | See §2 |
| `diff` | [ADR 0029](0029-structural-diffs.md) | Between two states, or for a proposal |
| `apply` | [ADR 0029](0029-structural-diffs.md) | A batch of `create`, `update`, `remove` and `use_template` |
| `create`, `update`, `remove`, `use_template`, `new_requirement` | the same | Single writes, for small changes |
| `export` | [ADR 0027](0027-exported-diagrams-gui-paused.md) | LikeC4 or Mermaid text, for the agent to show or commit |

- **Resources** are api.md §5 as written: `pernocta://element/{id}`, `requirement`, `view`,
  `kind`, `type`, `icon`. Resource subscriptions are revisions (3c) turned into
  resource-updated notifications.
- **Prompts:** `scope_change` (gather context for one element, then edit code within it),
  `review_drift` (walk the findings, propose fixes for a person to accept) and
  `propose_structure` (draft a structural change as a proposal for approval, ADR 0029).
- **Writes carry the actor** the API already takes: `agent:<client>/<model>` from the MCP
  client's identification where it gives one, else `agent:unknown`. ~~Elements an agent
  creates default to `lifecycle_status = "proposed"` (ADR 0019).~~ Amended 2026-11-13:
  their lifecycle is what the agent gives, and unstated otherwise. The deferred acceptance
  procedure stays deferred (decision of 2026-10-27): git records who committed.

### 2. `context_for_change`

The operation phase 2 called the core of the forward workflow. For an element, a
requirement or a view, in one result bounded in size:

- the record, rendered for reading: name, path, kinds, description, lifecycle;
- its ports and connections, each with the neighbour at the other end and that
  neighbour's exposed ports;
- the requirements it satisfies, with their sections rendered as text, as acceptance
  criteria; later the tests that verify them ([ADR 0032](0032-tests-verify.md));
- its bound code as locations with ranges, and the files that code lives in;
- the invariants whose graphs it takes part in, stated in words ("nothing reaches
  `vault.secrets` except through `vault.unlock`");
- the open findings on it and on its connections;
- for a requirement: the elements that satisfy it and everything above for each.

The result says what was left out when the bound was hit, and how to ask for it.

### 3. Registration

`pernocta init` gains `--mcp`, which writes `.mcp.json` for Claude Code and a short
snippet for `CLAUDE.md` or `AGENTS.md` saying what the tools are for and when to call
`check` and `diff`. It follows P5: detect existing files, show what would be written,
dry run by default in non-interactive use, no source edits. The full integration runner
stays deferred until a second integration needs it (ADR 0030's workflow is written by the
same `init`).

### 4. pernocta models itself, from now on

- The first commit after this ADR is accepted adds `pernocta/` to this repository: one
  element per package under `src/pernocta/`, bound `python:pernocta.<package>`, under a
  `core` element; the CLI and the MCP server as elements beside it; the packs as elements
  of their own. Coarse is the point ([ADR 0031](0031-measurement-before-features.md) §2).
- The rules this codebase already keeps informally become invariants as soon as
  [ADR 0030](0030-two-languages-import-edges-ci-gate.md)'s import edges exist: `sets` does
  not import `model`; nothing in the core imports a pack; `check` does not write.
- FOUNDING principles become requirements as work touches them, not all at once.
- Every slice from here is developed with the MCP server connected to the agent that
  writes the code, and the friction log (ADR 0031) records what that was like.

### 5. The agent evaluation follows dogfooding

Phase 2's agent evaluation (a task set per repository, run with and without the server,
comparing success, out-of-scope files touched and tokens) runs after one month of
dogfooding, in December 2026, when the tool descriptions have been through real use.
Running it earlier would measure the first draft of the tool descriptions.

## Consequences

- **Order of work:** this ADR, then ADR 0029 and ADR 0030 interleaved, with ADR 0031's
  instruments alongside. ADR 0027's exporters come as soon as a proposal needs a picture.
- **api.md:** §4.16 `context_for_change`; §8 "In MCP" written out: tools, resources,
  prompts, the actor, and the error mapping.
- **Dependency:** the `mcp` package.
- **The long-lived process** that the UI server was going to be is the MCP server.
- **Phase 2** resumes with M2.3 first; phase 3 is paused (ADR 0027).
- **CLAUDE.md** status line and the "Next" entry change accordingly.

## Added on implementation

**Steps 1 and 2 (2026-11-11):** the skeleton, the read tools and the resources.

- **The SDK is `mcp` 2.3** (`>=2.3.0,<3`), newer than the plan assumed. It speaks protocol
  2026-07-28 as well as the earlier handshake versions, and the server serves both. The
  project owner accepted its dependencies (pydantic, starlette, an HTTP stack).
- **The low-level server,** so output schemas are pernocta's generated result schemas.
  `pernocta.api.schemas` gained `GetResult`, `ListResult` and `CheckResult`; each tool's
  output schema is its result's, with only the definitions it uses.
- **Text content is the CLI's text, not the JSON twice** (project owner): `pernocta.text`
  now renders `show`, `check` and `list` for both the CLI and the server.
- **`list` gained `query`** (api.md §4.4), a case-insensitive filter over IDs, names,
  paths, titles and descriptions.
- **The project is found as the CLI finds it.** The roots capability this ADR's step 1
  and api.md §8 relied on is deprecated as of 2026-07-28 (SEP-2577), so the server uses the
  directory it starts in, or `-C`.
- **Change notifications reach both kinds of client.** On 2026-07-28 there is no
  `resources/subscribe`: a client opens a `subscriptions/listen` stream naming the URIs it
  follows. The server counts the URIs on open streams, and the URIs earlier clients
  subscribed to, and after a revision reads each again and notifies only those whose content
  changed. Earlier clients are kept per connection, since the SDK makes a session object per
  request.
- **Watching runs on the event loop** (`watchfiles.awatch`) with the session's work on its
  thread, as the UI server did (ADR 0023), rather than through `Session.watch`.
- **Tests** go through the SDK's own client: in-process in both protocol eras, and over
  stdio by starting `pernocta mcp` itself (`tests/test_mcp.py`).

**Step 3 (2026-11-11):** the write tools, `create`, `update`, `remove`, `use_template`
and `new_requirement`, as §1's table lists them.

- **The actor** is an agent named by the client's `clientInfo`, which both protocol eras
  carry, with the model from an optional `model` argument on every write (decision 4 of
  the plan). The API takes the actor and, until the change journal exists, discards it.
- **`proposed` by default** covers `use_template` too: `Session.use_template` gained
  `lifecycle_status` for the elements it creates (api.md §4.10), and the server gives
  `proposed` in the model. `create` gives it to an element unless the fields name another.
- **A write tells followers at once:** the server refreshes after every write, so a
  resource the write changed is notified before the tool's result returns.
- **Write results read as the CLI's do:** what was created, updated and removed, the
  findings added and resolved, and the files written (`pernocta.text`).
- `apply`, `diff` and `export` wait for ADRs 0029 and 0027.

**Step 4 (2026-11-11):** `context_for_change`, as the operation api.md §4.16 specifies,
the CLI's `pernocta context`, and the tool.

- **Requirements are linked, not included** (project owner): their ID, title, kind, file
  and `pernocta://` URI, with the sections the element names. Their text would fill the
  bound alone, and an agent can read a file.
- **The bound is a prefix.** Parts are kept in a fixed order of priority (record,
  requirements, invariants, findings, ports, neighbours, code, templates, children), item by
  item, and the first item that doesn't fit ends the result; the rest is listed as omitted,
  with how to ask for it. The result is measured and, if over the limit, built again with
  less to spend, so `size` is exact and within the limit whenever the first record fits.
- **Invariants include those whose paths could pass through the element**, not only those
  that name it: a new connection from it could break any invariant over a kind its ports
  carry. Whether a port may carry a kind is judged by name, with unknown kinds counting.
- **For a parent,** code is its descendants' and ports are those on its boundary.

**Step 5 (2026-11-12):** the prompts `scope_change` and `review_drift`.

- **A prompt carries its context.** Each is one user message: the instructions, then the
  text the matching operation prints, `context_for_change`'s for `scope_change` and
  `check`'s for `review_drift`. The agent starts with what pernocta knows rather than a
  first tool call, and the person sees the same text as at a terminal.
- **`scope_change` takes a requirement too,** as `context_for_change` does, and an
  optional `task`; without one, the agent asks. It tells the agent to change only the
  element's code, to propose a structural change before making it, and to report a
  violated invariant rather than work around it.
- **`review_drift` walks every finding, not only `D` codes,** most severe first, bounded at
  30,000 characters like `context_for_change`, with what was left out counted. Its
  optional `scope` is references separated by spaces or commas, since prompt arguments are
  strings. It proposes fixes and applies only those the person accepts.
- **Bad arguments are protocol errors** (invalid params) with the error's JSON, as for
  resources: a prompt has no result that could carry an error as a tool's does.
- **No argument completion** (`completion/complete`) yet. It would help a person typing an
  element path; whether hosts offer it, and whether it is missed, is for step 7 to show.
- `propose_structure` waits for ADR 0029, as planned.

**Step 6 (2026-11-12):** registration, `pernocta init --mcp` (cli.md §5.1).

- **`init --mcp` works on an existing project** as well as a new one: it creates the
  project only if there is none, so it can be run in a repository already modelled.
- **An existing `pernocta` entry in `.mcp.json` is left alone.** A person may have changed
  its command (`uv run pernocta`, a path), and running `init --mcp` again shouldn't undo
  that. Other servers are kept; the file is written back with two-space indentation, so a
  differently formatted file shows more change than the entry itself.
- **The section goes in `CLAUDE.md`, else `AGENTS.md`, else a new `CLAUDE.md`,** between
  marker comments, and is brought up to date wherever it already is. `.mcp.json` is Claude
  Code's, so its instruction file comes first. The section names `context_for_change` and
  `check`; `diff`, which this ADR's §3 also names, joins it with ADR 0029.
- **Verify starts the registered command** in the repository, as a host would, and lists
  its tools: the end-to-end check P5 asks of `pernocta doctor`, which doesn't exist yet.
  Failure is exit 1 with the reason.
- **Remove is `--remove`,** taking out the entry and the section, and deleting a file left
  empty, so a file is given back as it was. The project directory stays: it is the
  person's data, not part of the registration.
- **A plan is applied only as shown:** if a file changed after the plan was printed,
  nothing is written. Writes are atomic per file.
- **Lives beside the server** (`pernocta.mcpserver.registration`), not in the core API: it
  writes outside `pernocta/`, and verifying needs the SDK's client.

**Step 7 (2026-11-13):** pernocta models itself, in `pernocta/` (project owner's
decisions of 2026-11-13).

- **The shape is §4's, with C4's levels.** `pernocta` is a software system holding `core`,
  `cli`, `mcp_server` and `python_pack` as containers and `text` as a component; `core`
  holds one component per package, `problems` among them. Around it are `person`,
  `agent_host`, and the four stores of files pernocta reads and writes: `project_files`,
  `source_code`, `packs_dir` and `grammars`. Following C4 is a goal; until pernocta has C4
  kinds, the project's own kinds mimic them: `custom.person`, `custom.software_system`,
  `custom.container` and `custom.component`, each declaring `attrs.description` and, but
  for the person, `attrs.technology`, typed `any`.
- **Packages are bound by path** (`path:src/pernocta/api/**/*.py`): a `python:` binding to a
  package names its `__init__.py` only. Small top-level modules join the package they
  serve (`vocabulary.py` with `model`, `files.py` with `store`, `semver.py` with
  `registry`, `project.py` with `check`).
- **Connections are the boundary only:** fourteen, between the frontends and `api`, the
  core and its stores, and the registry and the Python pack, with types of the project's
  own and exact `affected_by` lists. Dependencies between packages wait for ADR 0030's
  `requires` and import edges.
- **One invariant:** nothing in `core` causes `cli`, `mcp_server` or `text`, except through
  `project_files`. Without the exception it was violated at once: the core writes files,
  and the server's watcher refreshes on them. That is the design, and now it is stated.
- **`problems` moved to its own module** (`pernocta.problems`), and `api` re-exports
  `Finding`, `Location`, `Severity` and the requirement kinds, so frontends import nothing
  of the core but `api`. Whether imports used only for type annotations count as
  `requires` is ADR 0030's to decide.
- **Written through the MCP server:** every record went through its tools, driven over
  stdio by the SDK's client as a host would. Setting up (`init`, `pack install`, `pack
  lock`, `pack fetch`, `init --mcp`) used the CLI. Two files were edited by hand: the
  `[packs]` and `[pack.python]` tables of `pernocta.toml`, since no command lists a pack
  in a project, and `.mcp.json`'s command, `uv run pernocta mcp` here, which `init --mcp`
  then kept.
- **Lifecycle:** `implementation` for pernocta's own elements; not stated for the six
  around it, whose lifecycle isn't pernocta's. `version` and `language_version` are empty:
  they need a version-scheme pack, and none ships yet.
- **Ceremony:** 83 records (24 elements, 28 ports, 14 connections, 1 invariant, 3 views, 4
  kinds, 9 types) for 17,660 bound lines, 4.7 per thousand, within ADR 0031's budget.

**Amended (project owner, 2026-11-13): no `proposed` by default.** From the friction log
of step 7: an agent modelling code that exists had to unset `proposed` from every element
it made. `create` and `use_template` now leave `lifecycle_status` unstated unless the
agent gives one; `use_template` takes it as an argument. The instructions, the
`scope_change` prompt and the section `init --mcp` writes ask agents to say
`implementation` for code that exists and `proposed` for what they suggest. §1's default
is replaced; P8's acceptance procedure stays deferred.

**Step 4, as planned (project owner, 2026-11-10):** `context_for_change` is wanted, with a size
bound of about 30 KB, adjustable per call. Full requirement text can fill that alone, so
how requirements are included (whole, the sections an element satisfies, or by reference)
is decided when the step starts. Writes take an optional `model` for the actor, falling
back to `agent:<client>/unknown` (decision 4 of the plan).
