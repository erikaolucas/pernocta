# The core API, version 0.1.0

> **Status: draft (2026-10-23; requirements added 2026-10-27).** The operations every frontend uses: the CLI
> ([cli.md](cli.md)), the MCP server (phase 2), and later the GUI
> ([ADR 0007](../decisions/0007-browser-first-frontend.md)). FOUNDING P6: anything one
> frontend can do, the others can, because they all call this API. Its version is semver
> ([ADR 0035](../decisions/0035-versions.md)): 0.1.0 until the first release is published,
> and 1.0.0 at the first stable one.

## 1. Principles

- **One module, `pernocta.api`.** Frontends import it and nothing deeper. Every operation
  returns an immutable result with one JSON form, so a command's `--format json` output
  and the MCP tool's structured result are the same object.
- **Every result carries the API version:** `"api": "0.1.0"`, a semver string (ADR 0035).
  A change that removes or renames a key, or changes a value's meaning, raises it; adding a
  key doesn't. It is raised when a release is published, by comparing the release's result
  schema with the last one published, not on each change: nothing refuses a result for its
  version, and slices add and remove operations without touching one. MCP tools' output
  schemas are generated from the same shapes.
- **Every result also has a summary:** a few lines of text for an agent's context (the
  MCP text content). The CLI's text output is the CLI's own and may say more.
- **Deterministic, quiet and local.** The same files give the same results, in the same
  order. The API never prints (on stdio, standard output is the MCP protocol channel),
  and never uses an LLM (P7). Only `fetch` uses the network (§4.11), as installing a pack
  would; every other operation reads what is on disk.
- **Code is pointed to, not served.** Agents have their own tools for reading and editing
  files (P4), so results give code as locations: files and the ranges of definitions in
  them, with `file://` URIs.
- **Positions are derived, never stored.** Line numbers and ranges in results, of code or
  of records in model files, are worked out from the files on each call. No file pernocta
  writes holds them (ADR 0020 §3), so they never cause a diff; the examples below show
  them as `…`.

## 2. Sessions

```python
from pernocta import api

session = api.open_project(start=Path.cwd(), packs_dir=None)
result = session.get("quakelog.sync")
print(result.to_json())
```

- **`open_project(start=None, packs_dir=None) → Session`** finds the project: the first
  `pernocta/pernocta.toml` in `start` or one of its parents (or `start` itself if it is the
  `pernocta/` directory). `packs_dir` defaults to `PERNOCTA_PACKS_DIR`, then the
  user-global packs directory. Raises `ProjectNotFound`.
- **Every operation sees the files as they are when it starts.** A session keeps what it
  loaded, with a record of everything the load read, listed and checked: the files under
  `pernocta/`, the code files packs include, the files requirements link to, the packs
  directory, and which grammars are available. It loads again only when one of those
  changed, and then reuses what it parsed before, by content (`src/pernocta/files.py`).
  Files are compared by size and modification time, and by content when they changed
  recently, so an edit within one tick of the clock isn't missed. A cached answer equals a
  fresh load (a property test checks it). A long-running frontend (the MCP server) keeps one
  session; the CLI opens one per command.
- A session is not thread-safe; a frontend that serves calls concurrently uses one per
  worker, or runs all of a session's work on one thread.
- **`Session.at(rev)`** is a context manager giving a `Snapshot`: the project as it was at a
  git revision (a ref, a SHA, `HEAD~1`), with the `rev` asked for, the full `commit` SHA, and
  the loaded `project` (ADR 0029 §1). The project's files and code are read from the
  commit, through `git ls-tree` and `git cat-file --batch`; the packs directory and the
  grammar cache are read from disk, as for the working tree. Within it, whatever reads
  files under the repository reads the commit's. Symbolic links and submodules are left
  out. A session keeps the last 8 commits it loaded. `rev` naming no commit raises
  `UsageError`; a project that doesn't load there, such as one whose files are of another
  format version (ADR 0035), raises `ProjectLoadError` naming the revision. A commit that
  doesn't hold the project, from before it existed, gives a `Snapshot` whose `project` is
  `None`: a state without the project, which a comparison (§4.13.1) treats as empty and
  `get` reports as `ProjectLoadError`.

## 3. References

Every operation that takes a record takes a **reference**: an ID (any case, with the
Crockford aliases; an `R-` ID names a requirement), a registry name with its sort
(`kind:c4.component`, `type:custom.event`, `domain:python`), a view by its name
(`view:root`), an element path (`quakelog.sync`), a port path (`quakelog.sync:fetch`),
or a template record reference (`custom:E-6Q2CA7KX`), as [cli.md §2](cli.md#2-references)
lists. A `T-` ID names an instance (ADR 0026).

**`<ref>@<rev>`** names a record as it was at a git revision (ADR 0034 §2): `get` reads it
from `Session.at(rev)`. A reference holds no `@` and a revision may (`HEAD@{1}`), so the
first `@` splits them. Only reading one record (`get`, `show`) takes one; any other
operation given one raises `UsageError`.

**`Session.resolve(ref) → Ref`** resolves one, without loading more than it needs:

```json
{"api": "0.1.0", "ref": "quakelog.sync", "record_type": "element", "id": "E-4V92381F", "context": "model", "path": "quakelog.sync"}
```

`context` is `model`, the owner of a template context (`custom`, a pack ID), or
`registry` for kinds, types and domains, which belong to no one context: they come from
the project, its packs or the core. `kind:`, `type:` and `domain:` are read first, so the
ports of a top-level element named `kind`, `type`, `domain` or `view` are referred to by
ID. `path` is
the shortest path (record-format §2.1), or `null` for records without one. A reference
that names nothing raises `UnknownReference`.

Records in results are referred to the same way, by a **reference object**:
`{"id": …, "record_type": …, "context": …, "path": …}`.

## 4. Operations

Each operation is a function of a session, in the slice of `pernocta.operations` that owns
it (§10, ADR 0034): `check(session, refs=(), …)` is `pernocta.operations.check.work.check`.
What several slices or the interfaces share stays in the core API, on `Session` or in
`pernocta.api.reading`: loading, revisions, resolving references, reading records, and the
write transaction (`pernocta.api.writes.commit`).

| Operation | Where | Writes | Result | CLI | MCP |
|---|---|---|---|---|---|
| `init(dir, name="project", actor)` | core (`init` and `mcp register` create projects) | yes | `InitResult` | `init` | (none: a project is set up by a person) |
| `Session.resolve(ref)` | core | no | `Ref` | (inside every command) | (inside every tool) |
| `Session.get(ref, depth=1)` | core: `reading.get` | no | `GetResult` | `show` | tool `get` |
| `Session.list(record_type, context="model", cursor=None, limit=100, query=None)` | core: `reading.list_records` | no | `ListResult` | (later) | tool `list` |
| `Session.refresh()`, `Session.revision()` | core | no | `RevisionResult` | (none) | resource updates (§8) |
| `Session.changes(since)` | core | no | `ChangesResult` | (none) | (with the MCP server) |
| `Session.watch(stop=None, step_ms=100)` | core | no | `RevisionResult`s, as they happen | (none) | (the MCP server watches the same files itself, §8) |
| `Session.at(rev)`, `Session.state(rev=None)`, `compare(base, head)` | core (§2, §4.13.1) | no | `Snapshot`, `State`, `Comparison` | `show <ref>@<rev>`, `status` | tool `get` with `<ref>@<rev>` |
| `status(session)` | `status` | no | `StatusResult` | `status` | (none: an agent compares with `diff`) |
| `diff(session, base="HEAD", head=None)` | `diff` | no | `DiffResult` | `diff` | tool `diff` |
| `log(session, ref=None, limit=20)` | `log` | no | `LogResult` | `log` | (none) |
| `check(session, refs=(), select=(), ignore=(), stats=False)` | `check` | no | `CheckResult` | `check` | tool `check`; prompt `review_drift`; resource `findings` |
| `context_for_change(session, ref, limit=30000)` | `context` | no | `ContextResult` | `context` | tool `context_for_change`; prompt `scope_change` |
| `format(session, check_only=False, actor)` | `format` | unless `check_only` | `FormatResult` | `format` | (none) |
| `lock(session, actor)` | `packs` | yes | `LockResult` | `pack lock` | (none) |
| `packs(session)` | `packs` | no | `PacksResult` | `pack list` | (later) |
| `install_pack(source, packs_dir=None, force=False)` | `packs` | the packs directory only | `InstallResult` | `pack install` | (none: installing a pack is a person's trust decision) |
| `fetch(session)` | `packs` | the grammar cache only | `FetchResult` | `pack fetch` | (none: fetching is a person's step) |
| `export(session, view=None, out=None)` | `export_likec4` | no: the slice writes the files | `ExportResult` | `export likec4` | (none yet) |
| `new_requirement(session, title, kind, parent=None, actor)` | `new_requirement` | yes | `NewRequirementResult` | `req new` | tool `new_requirement` |
| `create(session, record_type, fields, context="model", actor, view=None)` | `authoring` | yes | `WriteResult` | `element add`, `port add`, `link`, `invariant add`, `view add` | tool `create` |
| `update(session, ref, set={}, unset=(), actor)` | `authoring` | yes | `WriteResult` | `element edit\|move\|bind`, `port edit`, `view edit` | tool `update` |
| `remove(session, ref, actor)` | `authoring` | yes | `WriteResult` | `element remove`, `port remove`, `unlink` | tool `remove` |
| `use_template(session, template, parent=None, assign={}, copy=False, context="model", actor, lifecycle_status=None)` | `authoring` | yes | `WriteResult` | `template use` | tool `use_template` |
| `read(session, uri, media_type=None)` | the MCP server (`pernocta.mcpserver.resources`), reading what `show` and `check` register (§5) | no | `ResourceResult` | (none) | `resources/read` |

A registered operation is offered on the interfaces it registers for, whatever this table
says.

Operations planned for later versions, so that today's shapes leave room for them:
`search` (with the index), `trace` (with requirements), several changes applied as one
(`apply`, ADR 0029) and `diff` (ADR 0029).

### 4.1 `init`

Creates `<dir>/pernocta/` with `pernocta.toml` (`format = "0.18.0"`, `[project] name`, an empty
`[packs]`), `.gitignore`, an empty `model/` and an empty `packs.lock`; reads and changes
nothing else. Raises `AlreadyExists` if `<dir>/pernocta/` exists, and `UsageError` for a
name that isn't snake_case.

```json
{"api": "0.1.0", "written": ["pernocta/pernocta.toml", "pernocta/.gitignore", "pernocta/model", "pernocta/packs.lock"]}
```

Paths are relative to `dir`.

### 4.2 `check`

Loads the project with its packs and returns its findings: every severity, in the order
`load_project` gives them (by file, line and code). `refs` scope them as
[cli.md §5.2](cli.md#52-pernocta-check) says; `select` and `ignore` are sets of finding
codes.

```json
{
  "api": "0.1.0",
  "findings": [
    {
      "code": "G5",
      "severity": "error",
      "message": "lacks kind 'c4.software_system', which element server (custom:E-9T4FD3RD) requires",
      "location": {"file": "model/elements.toml", "line": …, "record": "E-85SYEMAH", "field": "kinds"}
    }
  ],
  "counts": {"error": 1, "warning": 0, "info": 0}
}
```

A location's `file` is relative to the `pernocta/` directory, or a pack's
`<id>/<version>/…`; keys that don't apply are `null`. Raises `ProjectLoadError` if the
model can't be loaded.

With `stats`, the result adds the model's size beside its code, the measure of ADR 0031
§2. It is always the whole project's, whatever `refs`, `select` and `ignore` say:

```json
"stats": {
  "records": {"element": 25, "port": 27, "connection": 14, "invariant": 1, "view": 3, "kind": 4, "type": 9},
  "total": 83,
  "elements": 25, "bound": 17, "planned": 0, "external": 6, "unmapped": 0,
  "bound_lines": 17966,
  "per_thousand_lines": 4.6
}
```

| Key | Meaning |
|---|---|
| `records` | The project's own records by type, in `model/`, with `template` for all of `templates/`; types with none are left out. Requirements are intent, not structure, and aren't counted |
| `elements`, `bound` | All elements, and those with a binding that names code |
| `planned` | Elements without children whose bindings name no code (P9), unless external. Parents wrap their children (ADR 0013) and are neither |
| `external` | Elements with `attrs.external = true`, under whichever kind declares it: they stand for something outside the system. An attribute while its meaning settles |
| `unmapped` | Files with code no element binds: the D4 findings |
| `bound_lines` | Lines some binding names, each counted once: a path binding's whole files, a symbol binding's definitions |
| `per_thousand_lines` | `total` per thousand `bound_lines`, to one decimal; `null` when no code is bound |

With `stats`, the result also has the project's **coupling** along declared `requires`
connections, and **`extracted`**, the same over the imports lifted to elements (ADR 0034
§7, ADR 0030 §4; `pernocta.metrics`), the whole project's too. `extracted` is left out
when no import was read:

```json
"coupling": {"elements": 37, "edges": 68, "reachable_pairs": 277, "propagation_cost": 0.2023,
             "cycles": [[{"id": "E-…", "record_type": "element", "context": "model", "path": "pernocta.core.store"}]],
             "siblings": [{"parent": {"id": "E-…", "record_type": "element", "context": "model", "path": "pernocta.core"}, "edges": 51}]},
"extracted": {"elements": 37, "edges": 109, "reachable_pairs": 347, "propagation_cost": 0.2535,
              "cycles": [[{}]], "siblings": [{"parent": {}, "edges": 51}], "undeclared": 0}
```

| Key | Meaning |
|---|---|
| `elements` | The graph's nodes: every element of the model except external ones |
| `edges` | In `coupling`, connections whose kinds definitely include `requires`, or a kind refining it, between two of those elements; possible edges aren't counted. In `extracted`, the lifted edges: imports from code one of them owns of code another owns. Edges to external elements aren't counted |
| `reachable_pairs` | Ordered pairs (*a*, *b*) where *a* reaches *b*, each element reaching itself |
| `propagation_cost` | `reachable_pairs` over the number of ordered pairs, to four places: the expected share of the system a change to one element can affect. `null` without elements |
| `cycles` | Groups of more than one element that all reach one another, each sorted by ID |
| `siblings` | Edges between two children of one parent, by parent (`null`: the top level), sorted by path. In a layer, ADR 0034 §3's rule 1 says there are none; which parents are layers is the project's own kind, so every parent is listed |
| `undeclared` | In `extracted` only: the D2 findings, lifted edges no `requires` connection declares |

Which elements count, parents beside their children or not, is still open.

### 4.3 `get`

One record, its neighbourhood, and the findings on it. `depth = 0` is the record alone;
`depth = 1`, the default, adds the neighbourhood; each further step nests `children` one
level deeper (an element's descendants, each with its own `children`).

```json
{
  "api": "0.1.0",
  "ref": {"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"},
  "record": {"id": "E-4V92381F", "kinds": {"exact": ["c4.component"]}, "name": "sync", "parent": "E-8JRH24SB"},
  "neighbourhood": {
    "parent": {},
    "children": [],
    "ports": [{"ref": {}, "connections": [{"ref": {}, "peer": {}}]}],
    "templates": [{"of": {}, "instance": {}}],
    "images": [],
    "invariants": [],
    "requirements": [{"ref": "R-EY9YGQ5V", "uri": "pernocta://requirement/R-EY9YGQ5V"}],
    "code": [{"binding": "python:quakelog.sync", "resolves": "yes", "locations": []}]
  },
  "findings": []
}
```

- **`record`** is the record's table as its file holds it, read as JSON: the shape the
  JSON Schemas in [`schemas/`](schemas/) describe. Absent fields are left out.
- **`revision`**, for `<ref>@<rev>` only: `{"rev": "HEAD~1", "commit": "<full SHA>"}`. The
  record, neighbourhood, findings and code locations are the commit's; a code location's
  `uri` is `null`, since the file on disk may not be what the commit holds (read it with
  `git show <commit>:<file>`). Resource URIs in the neighbourhood name the working tree's
  records.
- **`neighbourhood`** has the lists that apply to the record's type, as
  [cli.md §5.3](cli.md#53-pernocta-show) tabulates; each entry is built around reference
  objects (`{}` above stands for one). A port's entry for an output adds
  `"affected_by": {"<kind>": {"definite": […], "possible": […]}}`, the composed relation
  (ADR 0018).
- **`requirements`** are the requirements the record `satisfies`, as references and
  resource URIs.
- **`code`** is each binding, whether it `resolves` (`yes`, `no`, `unknown`, or `null`
  when nothing can check it: D9), and the locations it resolves to (ADR 0020 §6):

  ```json
  {"file": "src/quakelog/sync.py", "uri": "file:///…/src/quakelog/sync.py", "kind": "module",
   "range": {"start": {"line": …, "column": …}, "end": {"line": …, "column": …}},
   "name_range": {"start": {"line": …, "column": …}, "end": {"line": …, "column": …}}}
  ```

  `range` is the whole definition and `name_range` its name, as language servers tell
  them apart: an editor jumps to the name, a view highlights the whole. Lines and columns
  count from 1, columns in Unicode code points, and `end` is the position just after the
  last character, as in SARIF. `kind` is the language pack's word for the definition
  (`module`, `class`, `method`, …). `path:` bindings resolve to the files their glob
  matches, with `range` and `name_range` `null` and no `kind`; symbol bindings to the
  definitions their language pack finds (pack-api.md §9).

For a requirement, `record` is its front matter with the file it is in, and the
neighbourhood says what it is linked to:

```json
{
  "api": "0.1.0",
  "ref": {"id": "R-3FC8JVSW", "record_type": "requirement", "context": "model", "path": null},
  "record": {"id": "R-3FC8JVSW", "title": "What happens to events deleted upstream", "kind": "functional", "file": "requirements/R-3FC8JVSW-deleted-events.md"},
  "neighbourhood": {
    "satisfied_by": [{"ref": {}, "section": "options"}],
    "invariants": [],
    "parent": null,
    "children": [],
    "headings": [{"slug": "options", "text": "Options", "line": …}]
  },
  "findings": []
}
```

`satisfied_by` and `invariants` are the elements and invariants whose `satisfies` name the
requirement, each with the section named (`null` for the whole requirement). `parent` and
`children` are requirement references; `headings` are the sections a `satisfies` can name
(record-format §7.3), with the lines they are on.

### 4.4 `list`

The records of one type in one context, ordered by ID, a page at a time:

```json
{"api": "0.1.0", "items": [{"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync", "name": "sync"}], "next": "E-5F97P994"}
```

`next` is the cursor for the following page, or `null` after the last. `record_type` is
one of the model's record types, `requirement`, `kind`, `type` or `domain`. Kinds, types
and domains are listed by name, from the project, its packs and the core, with their
`owner` (`null` for the core) and `description`. Other records are listed with their `name` and
`description`, where they have them. Requirements, which belong to the
project and not to a template context, are listed with their `title`, and only in the
`model` context. `query`, if given, keeps the records whose ID, name, path, title or
description contains it, ignoring case; paging works the same on what it keeps. Full-text
search waits for the working store.

### 4.5 `format`

Rewrites the project's model and template files in canonical form (record-format §5);
records are unchanged. With `check_only`, writes nothing.

```json
{"api": "0.1.0", "rewritten": ["model/ports.toml"], "canonical": false}
```

`canonical` says whether every file already was. Raises `ProjectLoadError` if the model
can't be loaded.

### 4.6 `lock` and `packs`

```json
{"api": "0.1.0", "changed": true, "locked": [{"id": "c4", "version": "0.1.0", "hash": "sha256:…"}], "findings": []}
```

```json
{"api": "0.1.0", "packs": [{"id": "c4", "range": "*", "locked": "0.1.0", "installed": ["0.1.0"], "current": true}]}
```

`packs` lists each pack the project lists or needs; `range` is `null` for a pack needed
only by another, and `locked` is `null` for one not in the lock.

### 4.7 `read_resource`

```json
{"api": "0.1.0", "uri": "pernocta://element/E-4V92381F", "mime_type": "application/json", "text": "{…}"}
```

`read_resource(uri, media_type=None)`: `media_type` asks for another form of a resource,
if its registration offers one (§10). `text/html` renders a requirement's body (without its front matter or the generated
block's markers) with raw HTML escaped, links checked, and each heading's `id` its slug
(record-format §7.3), for frontends that show it without a Markdown library
(first for the web app, [ADR 0024](../decisions/0024-web-app.md) §7). Asking for a resource's own type returns it
as without; anything else is a `UsageError`.

## 5. Resources

What MCP exposes as resources, and any frontend can read through `read_resource`. Each is
registered by the slice it belongs to (§10): `findings` by `check`, the rest by `show`,
whose `get` links to them. The scheme is the core's: a URI is a reference, as an ID or a
path is (§3), and results hand URIs out whatever answers them. `pernocta.api.uris.uri`
builds every one, and the slices' templates too.

| URI | Content | Type |
|---|---|---|
| `pernocta://element/{id}`, `pernocta://port/{id}`, `pernocta://connection/{id}`, `pernocta://invariant/{id}`, `pernocta://instance/{id}`, `pernocta://view/{id}` | `get` at depth 1 | `application/json` |
| `pernocta://template/{owner}/{id}` | `get` of a template record | `application/json` |
| `pernocta://requirement/{id}` | The requirement file (record-format §7) | `text/markdown` |
| `pernocta://kind/{name}`, `pernocta://type/{name}`, `pernocta://domain/{name}` | `get` at depth 1 | `application/json` |
| `pernocta://icon/{kind}` | The kind's icon: its own, or the one its ancestors agree on, once K1 has found it usable | `image/svg+xml` |
| `pernocta://findings` | `check` | `application/json` |

Code is never a `pernocta://` resource: results
link to it with `file://` URIs (§1).

### 4.8 `new_requirement`

Creates `requirements/<ID>-<slug>.md` (record-format §7.1) with a new ID, front matter
(`id`, `title`, `kind` and, if given, `parent`) and an empty generated block; the body is
for a person or an agent to write next. The slug is the title's words in lower-case ASCII,
joined by hyphens and cut at 60 characters.

```json
{"api": "0.1.0", "id": "R-RQ3YNQSJ", "file": "requirements/R-RQ3YNQSJ-fetch-a-time-window-of-events.md"}
```

Raises `UsageError` for a title that is empty or more than one line, or a `kind` §7.1
doesn't define; `UnknownReference` for a `parent` that isn't a requirement; and
`ProjectLoadError` if the project can't be loaded. Editing a requirement is editing its
file (§1: agents have their own tools for that); its block is pernocta's (§4.5).

### 4.9 `create`, `update` and `remove`

The model's records are written through three operations: elements, ports, connections,
instances, invariants and views, and the project's own kinds and types. Each loads the project, makes the change in memory, and checks the changed project
before writing anything (§7).

- **`create(record_type, fields, context)`** adds one record. `fields` is its table in the
  shape `get` returns as `record` (§4.3; the JSON Schemas in `schemas/`), without an
  `id`: pernocta assigns a new one, unused in the model and its templates. `context` is `model`,
  or `custom` for the project's templates (ADR 0017); packs are never written. A new
  top-level element or instance of the project's templates goes in one template, named in
  the context as `custom:<template>`, which creates the template if it is new; any other
  template record goes in its top-level element's template (ADR 0026 §2).
- **`update(ref, set, unset)`** changes one record. Each field in `set` replaces that
  field's value whole: a list given is the new list, not an addition to it. Each name in
  `unset` removes a field, so it takes its default. The `id` can't change; a `name` can.
- **`remove(ref)`** removes one record. An element takes its ports with it, and the views
  of it, and a port its connections, since none of them can exist without their owner.
  Other views let go of a removed element: its list entries go; those views are listed in
  `updated`. Anything else that refers to the record (children's `parent`, invariants,
  `templates` entries naming it or naming an instance being removed,
  connections of other ports) makes the removal refused, naming each reference, so
  nothing is left dangling silently.
- **References in fields** may be given in any form §3 accepts, and are written as IDs:
  an element's `parent`, a port's `element` and the inputs in its `affected_by` lists
  (`unmodelled` stays as it is), a connection's `from` and `to`, an invariant's `from`, `to`, `within` and `unless_through`, a view's `of`, `elements`,
  `expanded` and `hidden`, and a `templates` entry's `instance`. A `templates` entry's
  `of` is a template record reference (`custom:E-…`, `<pack>:E-…`), and an instance's
  `template` a template reference (`custom:<name>`, `<pack>:<name>`).

```json
{
  "api": "0.1.0",
  "revision": 7,
  "created": [{"id": "E-7KQ2M4XD", "record_type": "element", "context": "model", "path": "quakelog.parser"}],
  "updated": [],
  "removed": [],
  "files": ["model/elements.toml"],
  "findings_added": [],
  "findings_resolved": []
}
```

`files` are the files written or removed, relative to `pernocta/`; they include
requirement files whose generated block changed (record-format §7.2). `revision` is the
session's revision that includes the write (§4.13): a write is a revision at once. `findings_added` and
`findings_resolved` compare the project's findings before and after the change, ignoring
line numbers, which shift with every write. A field that isn't valid raises `UsageError`;
a reference that names nothing, `UnknownReference`; a change that is refused,
`InvalidChange`.

### 4.10 `use_template`

Writes an instance of a template in one step (ADR 0026 §2): an `instance` record naming the
template `template` (`custom:<name>` or `<pack>:<name>`), and an image of each of the
template's records, the ones the template checks count: its elements, their ports, the
connections between those ports, and the invariants over them. Created top-level elements,
the images of the template's participants, go under `parent`, or the top level.

- **`assign`** maps parts of the template to existing records, which become their images,
  so an instance can be written around elements that exist already (structure-format
  §3.2). A part is a template record reference, an ID in the template's context, or a path
  within the template (`caller`, `caller.part`, `caller:out` for a port). An assigned
  participant stays where it is; an assigned child element must be inside the image of its
  template parent, an assigned port on the right element with the same direction, and an
  assigned connection between the right ports, or the call is refused.
- **Everything else is created,** copied from the template: names, kinds, types, `phase`,
  `affected_by` (its ports mapped to their images) and `attrs`. Invariants are copied as
  strong as their templates (ADR 0017 §6), without the template's `satisfies`.
- **Every image gets a `templates` entry** (`{ of, instance }`), so the instance is checked
  against its template. With `copy`, there is no instance record and no entry: the
  records are a starting point that keeps no link.
- `context` is where the instance is written: `model`, or `custom:<template>` for a
  template that follows another.
- `lifecycle_status`, if given, is set on every element it creates (ADR 0019); without
  it, their lifecycle is not stated.

The result is a `WriteResult` (§4.9): the records created, the assigned records updated,
and the findings added, including those the template checks find (M2 for an incomplete
instance, G5–G9 for conformance).

### 4.11 `fetch`

Downloads the Tree-sitter grammars that the domains of the project's packs declare
(record-format §3.10, ADR 0020 §1), into pernocta's grammar cache: `PERNOCTA_GRAMMARS_DIR`,
or the user's cache directory. It is the only operation that uses the network, and it
writes nothing in the project. Grammars come from `tree-sitter-language-pack` at the
version pernocta pins, whose release pins each platform's bundle of grammars by SHA-256.

```json
{"api": "0.1.0", "fetched": ["python"], "present": [], "source": "tree-sitter-language-pack 1.22.1"}
```

`present` are the grammars fetched already. Raises `FetchFailed` if the download fails,
and `UsageError` for a grammar pernocta doesn't have.

### 4.12 `install_pack`

Copies the pack in `source` (the directory holding its `pack.toml`) into the packs
directory, as `<packs dir>/<id>/<version>/` (record-format §9.1). Like `init`, it needs no
project. The pack is loaded first, as a project would load it, and refused with
`InvalidChange` if it can't be: a pack that doesn't load, or whose code can't be used
(K12). The copy is made beside the target and renamed into place, without byte-code
caches.

```json
{"api": "0.1.0", "id": "python", "version": "0.1.0", "path": "/…/pernocta/packs/python/0.1.0", "replaced": false, "already": false, "hash": "sha256:…"}
```

- **The same pack again** writes nothing: `already` is `true`.
- **A different pack under an installed version** raises `AlreadyExists`, since every lock
  that pins the version would stop matching (K10). With `force`, it is replaced, and
  `replaced` is `true`.
- **Installing a pack with code is trusting it** (pack-api.md §2): the import policy is a
  check, not a sandbox.

### 4.13 Revisions and watching

A session numbers what it sees of the project. Each time it loads and finds something
different from its last good load, whether an operation, a write or a watcher made it
look, it starts a **revision**:

```json
{"api": "0.1.0", "revision": 4, "loadable": true, "files": ["../src/quakelog/extra.py", "model/elements.toml"],
 "added": [], "changed": [{"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"}], "removed": [],
 "findings_added": [], "findings_resolved": [], "problems": []}
```

- **`files`** are the files that changed, relative to `pernocta/` (code as `../src/…`),
  or absolute outside the project (the packs directory). **`added`, `changed` and
  `removed`** are records, of the model, the project's templates, and requirements; the
  findings are compared without lines, as for writes (§4.9). Both parts are a comparison's
  (§4.13.1). The first revision, 1, is the first load, with nothing listed.
- **A project that stops loading** gives a revision with `loadable: false` and its
  `problems`, once until they change; operations meanwhile raise `ProjectLoadError`, and
  a client keeps showing what it had. The next good load is compared with the last good
  one.
- **`refresh()`** looks for changes now, and returns the new revision, if there is one.
  **`revision()`** returns the current one. **`changes(since)`** returns the revisions
  after `since`, with `current`; a client so far behind that the session no longer has
  them (it keeps the last 1000) gets `"reset": true` and reloads what it shows.
- **`watch(stop)`** yields revisions as files change, until the `threading.Event`
  `stop` is set, first one for a change made since the session's last load, if it had
  one, so nothing between a caller's last read and the watch is missed. It watches exactly what the last load read: the directories it listed,
  and those holding the files it read or checked (so never `.git` or a virtual
  environment), plus the grammar cache; when a load reads new directories, they are
  watched too. Events are gathered until `step_ms` pass without one, and once a second it
  also looks for changes nothing signalled. It uses `watchfiles`. A session is not
  thread-safe (§2): while it watches, use it from the watching thread only.


#### 4.13.1 Two states compared

`pernocta.api.compare.compare(base, head)` compares two states of a project (ADR 0029 §2).
A **state** (`pernocta.api.states.State`) is a loaded project, or none, as at a commit from
before the project existed, with its code: a digest of each piece of code its bindings name
(a `path:` binding's files whole, a symbol binding's definitions as their text) and of each
file a language pack includes. **`Session.state(rev=None)`** gives one, for the working
tree or a git revision, reading the code while that state's files are the ones read; a
state is plain data afterwards. The comparison is the core's, since `status`, `diff`,
revisions and writes all use it; it is not an operation of its own, and reads nothing.
Its JSON, everything sorted by ID within each record type:

```json
{
  "records": {
    "added": [{"id": "E-…", "record_type": "element", "context": "model", "path": "quakelog.cache"}],
    "changed": [{"ref": {}, "fields": [{"field": "lifecycle_status", "before": "proposed", "after": "implementation"}]},
                {"ref": {"id": "R-EY9YGQ5V", "record_type": "requirement", "context": "model", "path": null}, "fields": [], "body": true}],
    "removed": []
  },
  "lifecycle": [{"ref": {}, "before": "proposed", "after": "implementation"}],
  "findings": {"added": [], "resolved": []},
  "coupling": {"before": {}, "after": {}, "edges_added": [{"connection": {}, "from": {}, "to": {}, "pairs": 30}],
               "edges_removed": [], "cycles_formed": [], "cycles_broken": []},
  "extracted": {"before": {}, "after": {}, "edges_added": [{"connection": null, "from": {}, "to": {}, "pairs": 2}],
                "edges_removed": [], "cycles_formed": [], "cycles_broken": []},
  "scope": {"elements": [{"ref": {}, "files": ["src/quakelog/sync.py"]}], "unmapped": ["src/quakelog/extra.py"]},
  "bindings": [{"ref": {}, "binding": "python:quakelog.sync:Sync", "before": "no", "after": "yes",
                "added": [{"file": "src/quakelog/sync.py", "symbol": "quakelog.sync:Sync"}], "removed": []}],
  "requirements": [{"ref": {}, "satisfied_by_added": [{"ref": {}, "section": "acceptance-criteria"}],
                    "satisfied_by_removed": [], "sections_added": [], "sections_removed": []}],
  "invariants": [{"ref": {}, "kind": "trigger", "before": "holds", "after": "possibly violated",
                  "edges_added": [{}], "edges_removed": []}]
}
```

- **`records`**: the model's, the project's templates' and requirements'. A changed record
  lists the fields that differ, in its file's order, with their values as `get` gives them;
  `null` is an absent field. A requirement is changed when its front matter or its text
  changes, not its generated block, which pernocta writes from the model; `body` says
  whether its text changed, which is a file diff's to show.
- **`lifecycle`**: elements on both sides whose `lifecycle_status` changed.
- **`findings`**: added and resolved, compared without lines.
- **`coupling`**: each side's (§4.2), `null` for a side without the project; the `requires`
  edges added and removed, each with the ordered pairs it makes reachable on its side that
  would not be without it; and the cycles formed and broken.
- **`extracted`**: the same over the lifted imports, each side's `extracted` (§4.2), `null`
  for a side where no import was read; its edges have `connection: null`.
- **`scope`**: elements on both sides whose bound code changed, with the files it changed
  in. Only code a binding names counts: a symbol binding's definition, not the rest of its
  file. Where an element's bindings changed, only code both sides name counts, since the
  rest is the binding's change, in `records`. **`unmapped`**: changed files a language pack
  includes that no binding on either side names, less `[unmapped] exclude`. Files are
  compared by digest, not through git, so the same holds for any two states.
- **`bindings`**: bindings an element has on both sides that start or stop resolving, or
  name other code (`added`, `removed`: files for `path:` bindings, definitions for symbol
  bindings). A binding added or removed is a record change.
- **`requirements`**: requirements whose coverage changed: the elements and invariants that
  satisfy them, with the section each names, added and removed; and their sections
  (heading slugs) added and removed.
- **`invariants`**: invariants whose status changed (`holds`, `possibly violated`,
  `violated`, as G10 grades it; `null` on a side without it), or whose kind's graph gained
  or lost an edge, a connection that is, or may be, of that kind.

**`status(session)`** (the `status` slice) is the working tree against `HEAD`:
`{"api": …, "base": {"rev": "HEAD", "commit": "<full SHA>"}, "comparison": {…}}`.

**`diff(session, base="HEAD", head=None)`** (the `diff` slice, ADR 0029) compares the git
revision `base` with the revision `head`, or with the working tree when `head` is `None`:
`{"api": …, "base": {"rev": …, "commit": …}, "head": {"rev": …, "commit": …} | null,
"comparison": {…}}`. A revision naming no commit raises `UsageError`; a project that doesn't
load at one raises `ProjectLoadError`. Proposals, a list of changes applied in memory as a
third kind of state, and `apply` come later (ADR 0029 §4).

**`log(session, ref=None, limit=20)`** (the `log` slice, ADR 0034 §2) reads history from
git, each commit against its first parent, without loading the project at any commit: a
commit's records are its record files' TOML tables, compared by key, and a requirement is
its front matter and text, so commits of any format version read. With `ref`, resolved in
the working tree, the commits that changed that record, or changed a file the code of that
element or its descendants is in (the files its bindings name in the working tree, as `git
log -- <file>`); without, the commits that changed records:

```json
{"api": "0.1.0", "ref": {"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"},
 "entries": [{"commit": "<full SHA>", "author": "…", "date": "2026-11-17T16:05:16-05:00", "subject": "…",
              "records": [{"record_type": "element", "key": "E-4V92381F", "context": "model", "path": "quakelog.sync",
                           "change": "changed", "fields": ["description"]}],
              "code": ["src/quakelog/sync.py"]}],
 "more": false}
```

`path` is the record's in the working tree, `null` where it has none there; `code` paths
are from the repository's root; `more` says older commits were left out for `limit`. Outside
a git repository, `UsageError`.

### 4.14 Kinds, types and domains

`get` of a registry name gives, as `record`, its table as its file holds it (record-format
§3.6, §3.7, §3.10; for the core's own names, `unit`, `data`, `trigger`, `any` and
`nothing`, only a name and a description), and as `neighbourhood`:

| For | Neighbourhood |
|---|---|
| every name | `origin` (`owner`, `version`, `file`, `line`; all `null` for the core) and `uses`: each place that names it, as `{by, owner, location}`, where `by` is a reference object to the record that uses it (an element, a port, a kind's `refines`, …) or `null` (the configuration's `[conventions.kinds]`) |
| a kind | `sorts`; `refines`, `refined_by`, `includes`, `included_by` and `ancestors` (every element kind's include `unit`); `attrs`, as declared and inherited, with `type`, `default` and `declared_by`; and `icon`: `{uri, from}`, `from` being the kind whose icon it is, or `null` |
| a type | `refines`, `refined_by`, and `definition` |
| a domain | `capabilities`, those `implemented` by its pack's code, `grammars`, and `unusable`: why its bindings can't be checked, if they can't (D9) |

**Writing them.** The project's own kinds and types, named `custom.…`, are written with
`create`, `update` and `remove` (§4.9) as `kind` and `type`, keyed by `name` rather than
an ID, and only in the model. A name never changes, since records refer to it by name.
Removing one that is used is refused with `InvalidChange`, naming each use. A pack's
names, the core's, and domains are never written.

### 4.15 Views

What a view draws is [ADR 0021](../decisions/0021-views-and-scenes.md) §1. Views are drawn by
exporting them to LikeC4 and Mermaid ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md));
the core computes no scenes and keeps no positions. `scene`, `enter`, `place`, `follow` and
`layout` were removed with the GUI on 2026-11-10.

- **Views are records,** read with `get` and `list` and written with `create`, `update`
  and `remove` like any other.
- **`create(…, view)`** adds a new element to `view` (to its `elements`, unless the view's
  depth draws it already); without `view`, to its parent's primary view, or the root view
  for a top-level element (ADR 0021 §5). A view that changes is written in the same write,
  and listed in `updated`.

### 4.16 `context_for_change`

What a change needs, in one result ([ADR 0028](../decisions/0028-mcp-server-first.md) §2):
for an element, that element; for a requirement, each element whose `satisfies` names it
or one of its sections; for a view, each element it draws. For each element, in this order:

| Part | Content |
|---|---|
| `ref`, `record`, `parent` | The element, its record as `get` gives it, and its parent |
| `requirements` | The requirements it satisfies, as links: `id`, `title`, `kind`, `uri` (`pernocta://requirement/…`), `file` (relative to `pernocta/`), and the `sections` it names, each with its heading's `text` and `line`. Never the requirement's text (project owner, 2026-11-11): an agent reads the file when it needs it |
| `invariants` | Invariants that name the element, what contains it, what it contains, or its ports (`relation`: `names it`); then those over a kind its ports may carry (`same graph`), whose paths could pass through it. Each with a `statement` in words and its `status`: `holds`, `possibly violated` or `violated`, from G10 |
| `findings` | The findings on what the element covers, as `check` scoped to it (§4.2) |
| `ports` | The ports on its boundary (owned and exposed, record-format §3.9), each with `direction`, `kinds`, `type`, `description` where it has one ([ADR 0033](../decisions/0033-descriptions.md)), and its connections that leave the element, with the port at the other end |
| `neighbours` | The elements at the other end of those connections, each with its lifecycle, its `description` where it has one, and the ports on its boundary: the interfaces the change must keep working with |
| `code` | Where its code is, as `get` gives it (§4.3); for a parent, its descendants' |
| `templates` | Each template it follows: the template record, the instance, the template, and the instance's other elements |
| `children` | Its children |

For a requirement, `requirement` holds it as a link with all its sections, its parent and
its children; it is `null` otherwise.

**Size.** The result stays within `limit` characters of JSON (default 30000, at least 2000).
What is kept is a prefix of what an unbounded result would hold, in the order above:
elements in order, and within each the parts in order, item by item. What doesn't fit is
listed in `omitted`: the element (or `null` for whole elements), the part, how many items,
the elements left out by reference, and how to ask for them. The first element's record and
the `omitted` list are always there, so a very small limit can be exceeded; `size` is the
result's exact length.

```json
{"api": "0.1.0", "ref": {"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"},
 "limit": 30000, "size": 6278, "requirement": null,
 "elements": [{"ref": {}, "record": {}, "parent": {}, "requirements": [], "invariants": [], "findings": [],
   "ports": [], "neighbours": [], "code": [], "templates": [], "children": []}],
 "omitted": []}
```

A reference that isn't an element, a requirement or a view of the model is a `UsageError`.

### 4.17 `export`

The model as files another tool draws ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)).
`format` is `likec4` (Mermaid follows); `view`, a view's name, exports only that view, with
the whole model. `out` is the directory the files are for, by default
`pernocta/.cache/<format>/`: links to requirement files are relative to it. Nothing is
written: the result holds the files, and the CLI writes them. The output is canonical, so
the same model gives the same files, byte for byte.

```json
{"api": "0.1.0", "format": "likec4", "out": "/repo/pernocta/.cache/likec4",
 "files": {"likec4.config.json": "…", "pernocta.c4": "…"}}
```

**LikeC4** (version 1.60.0): `likec4.config.json`, naming the project, `pernocta.c4`,
with the specification, the model and the views, and `icons/<kind>.svg` for each kind
icon an element uses. Each view's description ends with the project's stats (§4.2) and
its findings. The mapping is ADR 0027 §1's, with the choices its implementation notes
record. An unknown format is a `UsageError`, and an
unknown view an `UnknownReference`.

## 6. Errors

All errors derive from `api.PernoctaError` and have a JSON form,
`{"api": "0.1.0", "error": {"type": …, "message": …}}`, with more keys where a type has them:

| Type | Raised when | Extra keys |
|---|---|---|
| `ProjectNotFound` | no `pernocta/pernocta.toml` in the start directory or above | `start` |
| `ProjectLoadError` | the model, its configuration or its lock can't be loaded | `problems`: `[{"location": …, "message": …}]` |
| `UnknownReference` | a reference names nothing | `ref`, `looked_for` |
| `UsageError` | arguments that don't make sense | |
| `AlreadyExists` | `init` into a directory that has a `pernocta/`, or `install_pack` over a different pack with the same version | `path` |
| `StaleWrite` | a file changed after the operation read it (§7) | `files` |
| `FetchFailed` | grammars that couldn't be downloaded (§4.11) | |
| `InvalidChange` | a write that would leave the project unable to load, or a removal of a record others refer to (§4.9) | `problems`: `[{"location": …, "message": …}]` |

The CLI exits with code 2, printing the message (or, with `--format json`, the error's
JSON). The MCP server returns a tool result marked as an error, with the JSON as its
structured content and the message as its text, so the agent can act on it.

## 7. Writing

- **Every writing operation takes an `actor`:**
  `Actor(kind="person" | "agent", name, model=None)`; for an agent, `name` is its host
  (for example `claude-code`) and `model` the model, which the MCP handshake doesn't give
  and so comes from the call or the server's configuration. It is what the change journal
  will turn into commit trailers (ADR 0001, P8); in version 0, which has no journal, it is
  checked and passed to the store.
- **A write is checked before it is made.** The changed files are rendered in memory and
  the whole project loaded from them, packs and checks included. A change that would leave
  the project unable to load raises `InvalidChange` and writes nothing. A change that only
  adds findings is written, and returns them: findings are graded and often expected
  while a model is being built (P14).
- **Writes never overwrite unseen changes.** An operation that writes compares each file it
  replaces with the content it loaded, and raises `StaleWrite`, writing nothing, if any
  changed in between.
- **Each file is replaced atomically** (a temporary file, then a rename). A write touching
  several files is not atomic as a whole; a failure part-way leaves some files written,
  which `check` and git show.
- **What agents create is proposed, until a person accepts it** (P8). Elements have a
  `lifecycle_status` (ADR 0019), but how a proposal is accepted waits for real use; until
  then authorship is what git records.

## 8. In MCP

`pernocta mcp` (cli.md §5.10, [ADR 0028](../decisions/0028-mcp-server-first.md)) serves one
session over stdio with the official Python SDK (`mcp`), as a thin layer over this API. It
serves clients on protocol 2026-07-28 and on the earlier, handshake-era versions.

- **One worker thread.** Every session call runs on one thread, a piece at a time (§2);
  the event loop only serves the connection.
- **Tools** are operations: `get` (§4.3), `list` (§4.4, with `query`), `check` (§4.2)
  `context_for_change` (§4.16) and `diff` (§4.13.1) read; `create`, `update`, `remove` (§4.9), `use_template` (§4.10) and `new_requirement`
  (§4.8) write. Each has an input schema, and an output schema that is the operation's
  result schema from §9 with the definitions it uses. A result carries the API's JSON as
  structured content and the CLI's text (cli.md §5) as its text content, not the JSON twice.
  Read-only tools are annotated so, `remove` as destructive; none is open-world.
- **Writes are the agent's** (§7): the actor is an agent named by the MCP client's
  `clientInfo` (`unknown` if it gives none), with the model a write's optional `model`
  argument names. An element an agent creates has no `lifecycle_status` unless its fields
  give one: an agent modelling code that exists says `implementation`, one proposing a new
  element says `proposed` (ADR 0019; ADR 0028 §1 as amended on 2026-11-13). A write is a revision at once, so followers of what it
  changed are told before the tool's result returns.
- **Errors** in a tool call are tool results marked as errors, whose text is the error's
  type and message (§6), then each problem on a line, so an agent can read and correct
  them. An unknown tool is a protocol error.
- **Prompts** are workflows a person starts, each one user message that says what to do
  and carries what pernocta knows for it, so the agent starts with the context rather than
  a first tool call. `scope_change` (`ref`, optional `task`) carries `context_for_change`'s
  text (cli.md §5.9) for an element or requirement, and asks the agent to change only the
  element's code, keep its ports working, leave its invariants unbroken, propose any
  structural change before making it, and `check` at the end. `review_drift` (optional
  `scope`: references separated by spaces or commas) carries `check`'s findings, errors
  first and within 30,000 characters, and asks for one fix per cause, in the code or the
  structure, applied only once a person accepts it. A missing or unknown argument, or a
  reference that names nothing, is a protocol error (invalid params) with §6's JSON as its
  data. `propose_structure` waits for structural diffs (ADR 0029).
- **Resources** are the registered ones (§5, §10): a resource with one URI is listed, and
  one with a template is offered as a URI template. `resources/list` lists the findings,
  and what templates list now: every requirement and every view; other records are
  reached by template.
  Reading one that names nothing is a protocol error (invalid params) with §6's JSON as
  its data.
- **Change notifications.** The server watches the files the session read, as `watch`
  does (§4.13), and refreshes after each change and once a second. After a new revision,
  from a file or from a write, it reads again every resource a client follows, and tells
  it about each whose content changed: through the client's `subscriptions/listen` stream
  on 2026-07-28, or `notifications/resources/updated` after `resources/subscribe` on the
  earlier versions. A revision that changes what `resources/list` lists (a requirement or
  view added or removed, or a project that stops or starts loading) is also a change of
  the resource list.
- **Instructions** sent at initialisation say what pernocta holds, when to use each tool,
  and that model files change only through the tools while requirement files are edited by
  hand.
- **Registration** is an operation the command line presents, not a tool: `pernocta mcp
  register` writes `.mcp.json` and a section for agents in `CLAUDE.md` or `AGENTS.md`, then
  verifies by starting the server (cli.md §5.10).
- **The project** is found as the CLI finds it: from the directory the server starts in,
  or `-C`. The MCP roots capability is deprecated as of 2026-07-28 (SEP-2577) and isn't
  used.
- **Results stay small:** `depth` and pagination bound them, and `context_for_change`
  bounds its own size (§4.16).

## 9. Result schemas

One JSON Schema describes every result, one `$defs` entry each: the core's, from
`pernocta.api.schemas`, and those registered operations add for their own results (§10).
It is made from what is registered, once per process, and is not committed, so no file
lists the slices ([ADR 0034](../decisions/0034-vertical-slices-cli-first.md) §4);
`uv run python -m pernocta.api.schemas` prints it. MCP's output schemas are taken from it
([ADR 0028](../decisions/0028-mcp-server-first.md)). Publishing it, and checking a release
for breaking changes against the last one published, is still to be designed.

The API was served over HTTP to the web app by `pernocta serve` (ADR 0023) until
2026-11-10, when the GUI was removed ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)).

## 10. Registration

*(ADR 0034 §3.)* `pernocta.api.operations` is the API between the interfaces (the command
line, the MCP server) and the operations. An operation slice is a module, or a package, of
`pernocta.operations` that declares what it offers in a module-level `OPERATIONS`: a tuple of
`Operation`s. Nothing lists the slices: `registered()` imports every module of the package,
in name order, and collects their operations. Two that claim one operation name, command
or tool are refused.

| `Operation` field | Meaning |
|---|---|
| `name` | Unique among operations |
| `params` | `Param`s: a name, a JSON Schema (its `default` and `description` are the default and the help), a check that returns the value or raises `UsageError`, whether it is required, and, for the command line, whether it is positional, the option's name where it isn't the parameter's, its metavar, and whether an `enum`'s values are flags of their own (`--produces`, `--consumes`) |
| `result` | The name of its result's schema, among §9's or those in `schemas` |
| `schemas` | The schemas it adds, built with `pernocta.api.schemas`' helpers |
| `run(invocation, arguments)` | The operation, given checked arguments with defaults filled in. The `Invocation` is where it runs (`-C`, or where the server is), as whom, the session, opened when first asked for, so an operation that needs no project (`init`, `mcp register`) never opens one, and `say`, for lines shown while it runs (`export likec4 --serve`) |
| `lines(result, finding, pernocta_dir, here)` | Its text, which the command line prints and the MCP server returns as text content |
| `notes(…)` | What to tell the person besides the result, which the command line writes to standard error, keeping standard output for the result, and the MCP server adds to the text |
| `writes` | Whether it writes |
| `terminal` | For the command line, if it presents the operation: its command's words, its help, its exit code from the result and the arguments, whether its text's first line is a headline (bold), and the help of the group its words name |
| `agent` | For the MCP server, if it presents it: the tool's name, title, description, and whether it is read-only or destructive |

**Prompts** are registered the same way, in a module-level `PROMPTS` of `Prompt`s: a name,
a title, a description, text `Argument`s, and `render(session, arguments, finding, here)`,
the message. `prompts()` collects them; only the MCP server presents them. `check`
registers `review_drift`, and `context` registers `scope_change`.

**Resources** too, in a module-level `RESOURCES` of `Resource`s: a URI, or a URI template
whose variables are one path segment each (`pernocta://template/{owner}/{id}`), a name, a
description, a media type, `read(session, uri, values)`, its text, and optionally
`listed(session)`, the URIs a template names now for `resources/list`, and `forms`, a read
for each other media type it offers. `resources()` collects them, by URI; two that claim one
URI or name are refused. Only the MCP server presents them. `show` registers the records,
registry names, icons and requirements, and `check` the findings (§5).

**What a slice owns:** its operations' work (a `work` module, functions of a session), their
text (a `text` module), the results and schemas only it returns, its prompts and its
resources. A slice
registers cheaply: its package's `__init__` imports only `pernocta.api.operations` and
`pernocta.api.schemas`, and imports its work when it runs. What two slices, or a slice and
an interface, share is the core API's: `get` and `list`, which `context` and the CLI's
reads use too; `init`, which `mcp register` calls too; scope and code locations, which
`check` and `context` both use; and the write transaction. No module outside a slice names
it.

`Operation.call(invocation, arguments)` checks the arguments (unknown ones, missing
required ones, each value's check) and runs the operation; both interfaces dispatch
through it.

**The command line** builds each command from the registration: a positional parameter is
an argument (an array one takes any number), a boolean an `--option` flag, an array a
repeatable option, an object an option taking JSON, an `enum` a choice, an integer a range
from `minimum` and `maximum`; every command takes `--format text|json`. Its help is the
registered help and the parameters' descriptions, and Click completes its commands and
options.

**The MCP server** makes each a tool: the parameters' schemas as its input schema, the
result's schema with the definitions it needs as its output schema. A write gains the
`model` argument, the agent's model, recorded as the actor: that is the server's own
concern, not the operation's.

**One slice may register for each interface separately** where their shapes differ:
`authoring` registers a command for each sort of change for the command line (`element
add`, `link`, …) and four tools in the records' own shape for the MCP server (`create`,
`update`, `remove`, `use_template`), all writing through the slice's work. Neither interface
has an operation of its own.
