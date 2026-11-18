# The `pernocta` command line

> **Status: draft (2026-10-23), for slice 1 step 5.** The CLI is one client of the core API,
> [api.md](api.md) (FOUNDING P6): every command is one API operation, and a command's
> `--format json` output is that operation's result, the same object the MCP server's
> matching tool returns. It is built with Click
> ([core-architecture.md §5](../design/core-architecture.md#5-dependencies)).
> Commands from later slices are listed in §6.

## 1. Invocation

```
pernocta [-C <dir>] [--packs-dir <dir>] <command> [options] [arguments]
pernocta --version
pernocta [<command>] --help
```

- **Finding the project.** pernocta looks for `pernocta/pernocta.toml` in the current
  directory and then in each parent, as git looks for `.git`. Running inside the `pernocta/`
  directory itself works too. `-C <dir>` runs the command as if started in `<dir>`, as
  git's `-C` does: the search starts there, and text output shows paths from there.
- **Finding packs.** The user-global packs directory (record-format §9.1), unless
  `--packs-dir` or the `PERNOCTA_PACKS_DIR` environment variable names another.
- **No command needs an LLM, and only `pack fetch` uses the network** (P7): it downloads
  the grammars packs read code with, as installing a pack would (§5.5). A check never
  downloads.

## 2. References

Wherever a command takes a record, any of these name it:

| Form | Example | Names |
|---|---|---|
| ID | `E-4V92381F`, `e-4v92381f`, `E-4V9238IF`, `T-5WQX2E9N` | A record of the model; `T-` is an instance. Case and the Crockford aliases (`I`, `L` → `1`, `O` → `0`) are accepted (record-format §2.1) |
| Element path | `quakelog.sync`, `usgs_event_service` | An element, by the names along its path |
| Port path | `quakelog.sync:fetch` | A port of the element the path names |
| Template record reference | `custom:E-6Q2CA7KX`, `testkit:P-TKC00001` | A record of a template context |
| Template | `custom:call`, `testkit:feed` | A template, for `template use` (record-format §3.5) |
| Requirement ID | `R-EY9YGQ5V` | A requirement (record-format §7) |
| Registry name | `kind:c4.component`, `type:custom.event`, `domain:python` | A kind, type or domain, from the project, a pack or the core (api.md §4.14) |
| View name | `view:root`, `view:quakelog` | A view, by its name (api.md §4.15) |
| At a revision | `quakelog.sync@HEAD~1`, `E-4V92381F@main` | Any of the above as it was at a git revision, for `show` only (api.md §3) |

A path is resolved to an ID before anything else happens. A reference that names nothing is a usage error (exit 2) that
says what was looked for.

## 3. Output and exit codes

- **Text** is for people. Locations are printed `<file>:<line>`, with the file relative to
  the current directory, so editors and terminals can jump to them; pack files are shown
  as `<pack>/<version>/<file>`. Colour is used only on a terminal, and never when
  `NO_COLOR` is set.
- **`--format json`** is for machines and agents, on the commands that offer it: one JSON
  object on standard output, the operation's result as [api.md §4](api.md#4-operations)
  gives it, with `"api": "0.1.0"`. An error is printed as its JSON form (api.md §6).
- **Exit codes:**

  | Code | Meaning |
  |---|---|
  | 0 | Done; for `check`, no errors among the findings shown |
  | 1 | `check`: an error among the findings shown. `format --check`: a file isn't canonical |
  | 2 | A usage error, a reference that names nothing, or a project that can't be loaded |

- **Messages to people go to standard error** (progress, what was written); results go to
  standard output.

## 4. Writing

Commands that write go through the store, so files stay canonical and diffs minimal
(ADR 0010). Edits to a project's own model and templates apply directly, as any edit
does, and are reviewed in git. Changes that reach outside the model (integrations, §6)
follow P5: detect, propose, apply after confirmation, verify, and remove. pernocta never
writes pack files.

## 5. Commands

### 5.1 `pernocta init [<dir>] [--name <name>]`

Creates a new, empty project in `<dir>` (default: the current directory), whatever else is
there:

```
<dir>/pernocta/
  pernocta.toml     # format = "0.18.0", [project] name, and an empty [packs]
  .gitignore        # ".cache/"
  model/            # empty
  packs.lock        # empty: no packs yet, so nothing unpinned (K9)
```

- `--name` is the project's name (snake_case); by default `project`.
- Nothing else in `<dir>` is read or changed. Detecting languages, docs and CI and
  proposing a seeded model is the guided `init` of phase 2.
- If `<dir>/pernocta/` exists, nothing is written and the command fails (exit 2).
- `check` on the new project reports nothing.

### 5.2 `pernocta check [<ref>…] [--format text|json] [--select-findings <codes>] [--ignore-findings <codes>] [--stats]`

Loads the project with its packs (`load_project`) and reports every finding: errors,
warnings and info.

- **`<ref>…`** limit the report to those records and what they contain: an element, its
  descendants, the ports they own, the connections with an end on those ports, and the
  invariants and template entries that name any of them. Findings that belong to no record
  (a file, the configuration, a pack) are left out when refs are given.
- **`--select-findings G5,G9`** keeps only these codes; **`--ignore-findings K11,K13`**
  drops them. Each takes a comma-separated list and may be repeated. Findings filtered out
  don't count toward the exit code.
- **`--stats`** adds the whole model's size, whatever the refs and filters (api.md §4.2):
  ```
  records: 83 (25 elements, 27 ports, 14 connections, 1 invariant, 3 views, 4 kinds, 9 types)
  elements: 25, 17 bound, 0 planned, 6 external
  unmapped: 0 files
  bound code: 17,966 lines; 4.6 records per thousand lines
  coupling: propagation cost 20.2% over 37 elements and 68 requires edges; 1 cycle
    cycle: pernocta.core.registry, pernocta.core.store, pernocta.core.code, pernocta.core.requirements
    between siblings: 52 (pernocta 1, pernocta.core 51)
  coupling of the imports: propagation cost 25.4% over 37 elements and 109 requires edges; 1 cycle
    cycle: pernocta.core.registry, pernocta.core.store, pernocta.core.code, pernocta.core.requirements
    between siblings: 51 (pernocta.core 51)
    undeclared (D2): 0
  ```
  The last lines are the coupling along `requires`, declared and of the lifted imports
  (api.md §4.2, ADR 0034 §7), with the edges between siblings by parent.
- **Exit code:** 1 if any error remains, otherwise 0. Warnings and info never fail.
- **Load errors** (the model can't be read) are printed like findings, with exit code 2.

Text:

```
pernocta/model/elements.toml:82: error G5 [E-85SYEMAH.kinds] lacks kind 'c4.software_system', which element server (custom:E-9T4FD3RD) requires
pernocta/model/ports.toml:108: warning G6 [P-QK3RZN04.type] may have a type outside that of port query (custom:P-9T4FD3RD) (at most messaging.request)
json/0.1.0/domains.toml:3: info K11 [json] domain 'json' declares 'set', but the pack provides no implementation: its values are unknown

1 error, 1 warning, 1 info
```

JSON: the result of `check` ([api.md §4.2](api.md#42-check)).

Findings are in the order `load_project` gives them: by file, line and code.

### 5.3 `pernocta show <ref>[@<rev>] [--depth <n>] [--format text|json]`

One record, with its neighbourhood and its findings. With `@<rev>`, as it was at a git
revision: the first line names the revision and its commit (`element quakelog.sync
(E-4V92381F) at HEAD~1 (3f2a…)`), and a revision that names no commit, or where the project
doesn't load, exits 2.

| Record | Shown with it |
|---|---|
| Element | its path (record-format §2.1), kinds, parent and children; its ports, each with its connections and the port at the other end; its `templates` entries (what it is an image of, in which instance); the invariants that name it |
| Instance | its template, and every image in the instance |
| Port | its element; its connections; its `affected_by` lists, and for an output its composed relation, definite and possible (ADR 0018); its `templates` entries |
| Connection | both ports, by path; its kinds, type and phase; its `templates` entries |
| Invariant | its shape, kind and references, by path; its `templates` entries |
| Template record | its context (pack or project); the same as above inside the context; and the records of the model that are its images, by instance |
| Requirement | its front matter and file; the elements and invariants that satisfy it, with the sections they name; its parent and children; its headings |

Then the findings located on the record, as `check` prints them. `--depth <n>` (default
1) sets how far the neighbourhood reaches. JSON: the result of `get`
([api.md §4.3](api.md#43-get)).

### 5.3a `pernocta status [--format text|json]`

The working tree against `HEAD`, as `git status` reports files (ADR 0034 §2): one line for
each change, in sections left out when nothing in them changed.

```
against HEAD (94f0574edcaf)

records:
  added    connection C-2KQ8M4ZD
  changed  element store (E-4V92381F): lifecycle_status

lifecycle:
  store: proposed → implementation

code changed:
  store: src/app/store.py

unmapped:
  src/app/extra.py

coupling:
  propagation cost 50.0% → 75.0%
  edges between siblings 0 → 1
  + store requires util: 1 pair more

findings:
  + src/app/extra.py:1: info D4 no element binds extra: 1 of the 1 top-level definitions here
```

- **Sections:** `records` (added, changed with the fields that changed, and `text` for a
  requirement's text; removed), `lifecycle`, `code changed` (elements whose bound code
  changed, by file), `unmapped` (changed files a language pack includes that no element
  binds), `bindings`, `requirements`, `invariants`, `coupling` (when it moved: the
  propagation cost, the edges between siblings, the `requires` edges added and removed with
  the pairs each made reachable, and cycles formed and broken, by path), `coupling of the
  imports` (the same over the lifted imports, with the undeclared edges) and `findings`
  (`+` added, `-` resolved). With nothing changed: `nothing changed`.
- **The comparison** is api.md §4.13.1's; JSON is the `status` result (api.md §4).
- **Exit code:** 0, whatever changed; 2 outside a git repository, without a commit, or
  when the project doesn't load at `HEAD` (such as files of another format version).

### 5.3b `pernocta diff [<base>] [<head>] [--format text|json]`

Two states of the project compared by structure and intent (ADR 0029): the git revision
`<base>`, `HEAD` by default, and the revision `<head>`, or the working tree when there is
none. `pernocta diff` is `status` with a first line naming both states; `pernocta diff
origin/main` is a branch's change; `pernocta diff v1 v2`, two releases'.

```
from HEAD~1 (94f0574edcaf) to HEAD (96cbecbc6808)

records:
  changed  element pernocta.operations.status (E-80J0YRG7): lifecycle_status, binds, description

lifecycle:
  pernocta.operations.status: proposed → implementation
```

- **Sections** are `status`'s (§5.3a), with `nothing changed` when there are none.
- **JSON** is the `diff` result (api.md §4.13.1); the MCP tool `diff` returns the same, with
  this text.
- **Exit code:** 0, whatever changed; 2 when a revision names no commit or the project
  doesn't load at one.
- **Later** (ADR 0029 §3, ADR 0034 §2): `--format markdown` for pull requests, then
  LikeC4 with `--view`; proposals and `pernocta apply`.

### 5.3c `pernocta log [<ref>] [--limit <n>] [--format text|json]`

The commits that changed a record, or its element's code, newest first (ADR 0034 §2);
without `<ref>`, every commit that changed records. `--limit` (default 20) keeps the newest.

```
log of element pernocta.operations.status (E-80J0YRG7)

96cbecbc6808 2026-11-17 Erika Lucas: status command
  changed: lifecycle_status, binds, description
  code src/pernocta/operations/status/__init__.py
6fcde4f46c41 2026-11-16 Erika Lucas: Accept VSA ADR, apply slices and allow invariants over element kinds
  changed: description
```

- **A record's change** is its table's, compared with the commit's first parent: `added`,
  `removed`, or `changed` with the fields that changed (`text` for a requirement's text).
  Without `<ref>`, each record is named by type, and by its path where the working tree
  still has it; at most 10 under a commit, then a count.
- **Code** is listed by file: a commit that changed a file the element's code, or its
  descendants', is in, by the bindings the working tree has. A file renamed since isn't
  followed.
- **Older formats read:** history is read as TOML tables, not loaded, so commits from
  before the current format version are listed like the rest.
- **Exit code:** 0; 2 outside a git repository, or for a reference that names nothing in the
  working tree.

### 5.4 `pernocta format [--check] [--format text|json]`

Rewrites the project's model and template files in canonical form (record-format §5): what
S1 reports after a hand edit or a git merge. Records are unchanged; only their text is.
Prints the files it rewrote, or that every file is canonical. With `--check`, writes
nothing and exits 1 if any file isn't canonical, for CI. Pack files are never rewritten.
The first command built from its operation's registration (api.md §10, ADR 0034).

### 5.5 `pernocta pack install`, `pack lock`, `pack fetch` and `pack list`

- **`pack install <dir> [--force] [--format text|json]`** installs the pack in `<dir>`
  (the directory holding its `pack.toml`) into the packs directory, for every project; no
  project is needed. It refuses a pack that doesn't load or whose code can't be used, and
  a different pack under an installed version unless `--force`. Installing a pack with
  code is trusting it, which it says. JSON: the result of `install_pack`
  ([api.md §4.12](api.md#412-install_pack)).
- **`pack lock`** resolves the packs `[packs]` lists, and what they require, to the newest
  installed versions that fit, and writes `pernocta/packs.lock` (record-format §9.5). It
  prints the versions chosen, and the resolution's findings. Exit 1 if packs can't be
  resolved.
- **`pack fetch`** downloads the Tree-sitter grammars the project's packs declare
  (record-format §3.10) into pernocta's grammar cache (`PERNOCTA_GRAMMARS_DIR`, or the
  user's cache directory), and prints which it fetched and which were fetched already. It
  is the only command that uses the network; until it has run, what packs read with a
  grammar is unknown, and `check` shows K15. JSON: the result of `fetch`
  ([api.md §4.11](api.md#411-fetch)).
- **`pack list`** shows, for each pack the project lists or needs: the range asked for,
  the version locked, the versions installed, and whether the lock is current.

### 5.6 `pernocta req new <title> --kind <kind> [--parent <ref>] [--format text|json]`

Creates a requirement file in `pernocta/requirements/`, with a new ID, its front matter
and an empty generated block, and prints its path; write its body next. Requirements are
otherwise edited by hand, by people or agents, so there is no `req edit`; `check` reports
what their edits leave stale (record-format §7.4). `--kind` is one of
`functional`, `quality`, `constraint` and `external`; `--parent` names the requirement it
refines. `pernocta show <R-ID>` shows a requirement: its front matter, the elements and
invariants that satisfy it (with the sections they name), its parent, children and
headings. JSON: the result of `new_requirement`
([api.md §4.8](api.md#48-new_requirement)).

### 5.7 Authoring

Each command is one `create`, `update` or `remove` ([api.md §4.9](api.md#49-create-update-and-remove)):
the change is checked in memory and written only if the project still loads, and never
over files changed meanwhile. Wherever a command takes a record, any reference (§2) names
it; `--context custom` on an `add` writes into the project's templates (`--context custom:<template>` for a new top-level element, ADR 0026)
(`pernocta/templates/`), where references are template IDs.

| Command | Does |
|---|---|
| `pernocta element add <name> [--parent <ref>] [--kind <kind>]… [--lifecycle-status <status>] [--bind <binding>]… [--satisfies <req>]… [--description <text>]` | Create an element: top-level unless given a parent; `--kind` gives its kinds exactly |
| `pernocta element edit <ref> [--name <name>] [--kind <kind>]… [--lifecycle-status <status>] [--satisfies <req>]… [--description <text>] [--unset <field>]…` | Change an element's fields; a repeated option replaces that field's list |
| `pernocta element move <ref> (--parent <ref> \| --top-level)` | Move an element into another parent, or to the top level |
| `pernocta element bind <ref> <binding>… [--remove]` | Add bindings to an element's `binds`, or remove them |
| `pernocta element remove <ref>` | Remove an element with its ports and their connections |
| `pernocta port add <element> <name> (--produces \| --consumes) [--kind <kind>]… [--type <type>] [--description <text>]` | Create a port |
| `pernocta port edit <ref> [--name <name>] [--kind <kind>]… [--type <type>] [--description <text>] [--unset <field>]…` | Change a port's fields |
| `pernocta port remove <ref>` | Remove a port with its connections |
| `pernocta link <from-port> <to-port> [--kind <kind>]… [--type <type>] [--phase <phase>] [--description <text>]` | Create a connection |
| `pernocta unlink (<connection> \| <from-port> <to-port>)` | Remove a connection, or every connection from one port to the other |
| `pernocta invariant add <kind> --shape no_path\|no_cycle [--from <ref>]… [--to <ref>]… [--within <ref>]… [--unless-through <ref>]… [--satisfies <req>]… [--description <text>]` | Create an invariant |
| `pernocta invariant remove <ref>` | Remove an invariant |
| `pernocta template use <template> [--parent <ref>] [--as <part>=<ref>]… [--copy]` | Write an instance of a template, `<owner>:<name>`: an instance record and its images; created participants go under `--parent` (api.md §4.10) |

- **`--fields <json>`**, on every `add` and `edit`, gives fields as a JSON object in the
  record's shape (api.md §4.3), for what the options don't cover: `kinds` as `must` and
  `may`, `affected_by`, `attrs`, `templates`. Options win over the same field in it.
- **`--kind`** sets `kinds = { exact = […] }`; **`--type`** sets `type = { exact = … }`.
- **An invariant's `<ref>`** may be `kind:<element kind>`: every element of that kind,
  including those added later (record-format §3.8).
- **Output:** what was created, updated or removed, by path and ID, then the findings the
  change added and resolved. `--format json` prints the result of the operation. A change
  that is refused exits 2 and says why; one that adds findings is written, and exits 0.

### 5.8 Views

| Command | Does |
|---|---|
| `pernocta view add <name> [--of <ref>] [--depth <n>] [--primary] [--element <ref>]…` | Create a view |
| `pernocta view edit <ref> [--name <name>] [--depth <n>] [--element <ref>]… [--expanded <ref>]… [--hidden <ref>]… [--unset <field>]…` | Change a view's fields; a repeated option replaces that field's list |
| `pernocta view remove <ref>` | Remove a view |

`pernocta element add` takes `--view <ref>` to add the new element to a view; without it,
it is added to its parent's primary view, if there is one
([ADR 0021](../decisions/0021-views-and-scenes.md) §5). Views are drawn by `pernocta export`
([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)); `view show`, `view enter`,
`view place`, `view layout` and `pernocta serve` were removed with the GUI on 2026-11-10.

### 5.9 `pernocta context <ref> [--limit <n>] [--format text|json]`

What a change to an element needs, or to each element of a requirement or a view (api.md
§4.16): its record, requirements as links to their files, invariants in words with whether
they hold, findings, ports and their connections, neighbours' ports, code locations,
templates and children. `--limit` bounds the JSON in characters (default 30000); what
doesn't fit is listed at the end, with how to ask for it.

### 5.10 `pernocta mcp`

Serves the project to an agent over MCP, on stdin and stdout, until the client disconnects
([ADR 0028](../decisions/0028-mcp-server-first.md), api.md §8). A host starts it in the
repository, or with `-C <dir>`; `--packs-dir` and `PERNOCTA_PACKS_DIR` work as for every
command. It finds the project as every command does, and exits 2 if there is none; once it
runs, a project that stops loading is reported by each tool, not by exiting. Nothing is
written to stdout but the protocol; warnings go to stderr. Its tools, prompts and resources
are api.md §8's. `pernocta mcp register` registers it; for Claude Code, `.mcp.json`
holds:

```json
{"mcpServers": {"pernocta": {"command": "pernocta", "args": ["mcp"]}}}
```

A bare `pernocta mcp` is the entry point's, which starts the server; `pernocta mcp
<command>` is the command line's (ADR 0034 §4).

**`pernocta mcp register [--remove] [--yes] [--name <name>] [--format text|json]`**
registers the server for agents working in the directory (`-C`, or here), following P5
([ADR 0028](../decisions/0028-mcp-server-first.md) §3); it is the operation slice
`mcp_registration` ([ADR 0034](../decisions/0034-vertical-slices-cli-first.md) §4),
`init --mcp` until 2026-11-16. It creates the project first, named `--name`, if
`pernocta/` doesn't exist, and otherwise leaves the project alone. It writes two files
and reads nothing else:

- **`.mcp.json`** gains `"pernocta": {"command": "pernocta", "args": ["mcp"]}` under
  `mcpServers`, beside any servers already there. An existing `pernocta` entry is left as
  it is, since a person may have changed its command. A `.mcp.json` that isn't a JSON
  object with an object `mcpServers` is refused (exit 2). The file is written back with
  two-space indentation.
- **A section for agents**, between `<!-- pernocta:begin … -->` and `<!-- pernocta:end -->`
  lines, saying what the tools are for and when to call `context_for_change` and `check`.
  Wherever the section already is, it is brought up to date in place; otherwise it is added
  after a blank line at the end of `CLAUDE.md`, else of `AGENTS.md`, else in a new
  `CLAUDE.md`.

It proceeds in P5's steps:

1. **Detect and propose.** It prints what it would do to each file, with a unified diff,
   and notes what the person should know, such as `pernocta` not being on `PATH`.
2. **Apply** only with `--yes`. Without it the command is a dry run, at a terminal or not,
   and says so: confirming is running it again with `--yes`, the same for a person and an
   agent. If a file changed after it was shown, nothing is written (exit 2).
3. **Verify.** It starts the registered command in the directory, as a host would, and
   lists its tools. Failing to is exit 1, with the reason. With nothing to write, it verifies what is
   there.
4. **Remove.** `--remove` takes out the `pernocta` entry, and the section. A file left with
   nothing else in it is deleted. A section added at the end of a file is removed with the
   blank line before it, so the file is as it was, with a final newline. The project stays.

A section written by `init --mcp`, whose first line says so, is found and brought up to
date. The full integration runner (`pernocta integration`, §6) takes this over when a
second integration needs it.

### 5.11 `pernocta export likec4 [--view <name>] [--out <dir>] [--serve [--port <n>]]`

Writes the model as a LikeC4 workspace (api.md §4.17,
[ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)), by default to
`pernocta/.cache/likec4/`, which `pernocta/.gitignore` leaves out of git; a project that
wants it committed passes `--out`. Only the files whose content changed are written, and
each is printed (`wrote pernocta/.cache/likec4/pernocta.c4`). `--view` exports one view.
To look at it, open the directory with the LikeC4 VS Code extension, or pass `--serve`.

**`--serve`** then runs LikeC4's own dev server on the export, which prints its address
(`http://localhost:5173/` unless `--port` says otherwise). It watches the project as the
MCP server does, and exports again whenever the model or its code changes; LikeC4 reloads
what changed, so the picture follows the model. A change that leaves the project unable to
load is reported on stderr and the server keeps running. It runs until Ctrl-C (or SIGTERM,
or the terminal closing), which stops the server too, and exits 0; if the server exits by
itself, with the server's exit code. LikeC4 is run as `$PERNOCTA_LIKEC4` (a command, split
like a shell's), else `likec4` from the PATH, else `npx --yes likec4@1.60.0`, which needs
Node.js and fetches LikeC4 the first time. With none of them, it exits 2.

## 6. Later commands

| Command | Purpose | When |
|---|---|---|
| `pernocta trace <ref> [--up\|--down]` | Requirement → elements → code, or the reverse | with requirements and the index |
| `pernocta element accept` | Record a person accepting what an agent proposed (P8) | when ADR 0019's deferred procedure is decided |
| `pernocta init --guided` | Detect, propose, apply and verify a setup for an existing repository (phase 2) | phase 2 |
| `pernocta integration add\|remove\|list <integration>` | Add, remove or list integrations (P5) | phase 2 |
| `pernocta doctor` | Health of the model, index, indexers and integrations | phase 2 |
| `pernocta export mermaid [--view <name>]` | Mermaid diagrams ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md) §2) | after the LikeC4 exporter |
| `pernocta index [--rebuild]` | Build or update the index | with the index |
| `pernocta migrate` | Upgrade files from an older format | after format 1.0.0 ([ADR 0035](../decisions/0035-versions.md)) |
