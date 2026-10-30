# The core API, version 0

> **Status: draft (2026-10-23; requirements added 2026-10-27).** The operations every frontend uses: the CLI
> ([cli.md](cli.md)), the MCP server (phase 2), and later the GUI
> ([ADR 0007](../decisions/0007-browser-first-frontend.md)). FOUNDING P6: anything one
> frontend can do, the others can, because they all call this API. Version 0 lasts until
> the first release, which is version 1.

## 1. Principles

- **One module, `pernocta.api`.** Frontends import it and nothing deeper. Every operation
  returns an immutable result with one JSON form, so a command's `--format json` output
  and the MCP tool's structured result are the same object.
- **Every result carries the API version:** `"api": 0`. A change that removes or renames a
  key, or changes a value's meaning, raises the version; adding a key doesn't. MCP tools'
  output schemas are generated from the same shapes.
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
result = session.check()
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
  worker, or, as the UI server does (§9), runs all of a session's work on one thread.

## 3. References

Every operation that takes a record takes a **reference**: an ID (any case, with the
Crockford aliases; an `R-` ID names a requirement), a registry name with its sort
(`kind:c4.component`, `type:custom.event`, `domain:python`), a view by its name
(`view:root`), an element path (`quakelog.sync`), a port path (`quakelog.sync:fetch`),
or a template reference (`custom:E-6Q2CA7KW`), as [cli.md §2](cli.md#2-references) lists.

**`Session.resolve(ref) → Ref`** resolves one, without loading more than it needs:

```json
{"api": 0, "ref": "quakelog.sync", "record_type": "element", "id": "E-4V92381F", "context": "model", "path": "quakelog.sync"}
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

| Operation | Writes | Result | CLI | MCP |
|---|---|---|---|---|
| `init(dir, name="project", actor)` | yes | `InitResult` | `init` | (none: a project is set up by a person) |
| `Session.check(refs=(), select=(), ignore=())` | no | `CheckResult` | `check` | tool `check` |
| `Session.get(ref, depth=1)` | no | `GetResult` | `show` | tool `get`; resources (§5) |
| `Session.list(record_type, context="model", cursor=None, limit=100)` | no | `ListResult` | (later) | resource lists; tool `search` until there is one |
| `Session.resolve(ref)` | no | `Ref` | (inside every command) | (inside every tool) |
| `Session.format(check_only=False, actor)` | unless `check_only` | `FormatResult` | `format` | (none) |
| `Session.lock(actor)` | yes | `LockResult` | `pack lock` | (none) |
| `Session.packs()` | no | `PacksResult` | `pack list` | (later) |
| `install_pack(source, packs_dir=None, force=False)` | the packs directory only | `InstallResult` | `pack install` | (none: installing a pack is a person's trust decision) |
| `Session.fetch()` | the grammar cache only | `FetchResult` | `pack fetch` | (none: fetching is a person's step) |
| `Session.read_resource(uri)` | no | `ResourceResult` | (none) | `resources/read` |
| `Session.refresh()`, `Session.revision()` | no | `RevisionResult` | (none) | (with the MCP server: resource updates) |
| `Session.changes(since)` | no | `ChangesResult` | (none) | (with the MCP server) |
| `Session.watch(stop=None, step_ms=100)` | no | `RevisionResult`s, as they happen | (none) | (with the MCP server: resource updates) |
| `Session.new_requirement(title, kind, parent=None, actor)` | yes | `NewRequirementResult` | `req new` | tool `write_requirement` (phase 2) |
| `Session.create(record_type, fields, context="model", actor)` | yes | `WriteResult` | `element add`, `port add`, `link`, `invariant add` | tool `write_element` (phase 2) |
| `Session.update(ref, set={}, unset=(), actor)` | yes | `WriteResult` | `element edit\|move\|bind`, `port edit` | tool `write_element` (phase 2) |
| `Session.remove(ref, actor)` | yes | `WriteResult` | `element remove`, `port remove`, `unlink` | tool `remove_element` (phase 2) |
| `Session.scene(view, mode=None, reveal=())` | no | `SceneResult` | `view show` | (with the GUI) |
| `Session.enter(ref=None, actor)` | when it creates a view | `EnterResult` | `view enter` | (with the GUI) |
| `Session.place(view, moves, mode=None, actor)` | yes | `WriteResult` | `view place` | (with the GUI) |
| `Session.follow(view, refs)` | no | `FollowResult` | (none) | (with the GUI) |
| `Session.layout(view, scope=None, actor)` | yes | `WriteResult` | `view layout` | (with the GUI) |
| `Session.use_template(template, name, parents=(), assign={}, copy=False, context="model", actor)` | yes | `WriteResult` | `template use` | tool `use_template` (phase 2) |

Operations planned for later versions, so that today's shapes leave room for them:
`search` (with the index), `trace` (with requirements), `context_for_change`, several
changes applied as one, and `export_diagram`.

### 4.1 `init`

Creates `<dir>/pernocta/` with `pernocta.toml` (`format = 1`, `[project] name`, an empty
`[packs]`), `.gitignore`, an empty `model/` and an empty `packs.lock`; reads and changes
nothing else. Raises `AlreadyExists` if `<dir>/pernocta/` exists, and `UsageError` for a
name that isn't snake_case.

```json
{"api": 0, "written": ["pernocta/pernocta.toml", "pernocta/.gitignore", "pernocta/model", "pernocta/packs.lock"]}
```

Paths are relative to `dir`.

### 4.2 `check`

Loads the project with its packs and returns its findings: every severity, in the order
`load_project` gives them (by file, line and code). `refs` scope them as
[cli.md §5.2](cli.md#52-pernocta-check) says; `select` and `ignore` are sets of finding
codes.

```json
{
  "api": 0,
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

### 4.3 `get`

One record, its neighbourhood, and the findings on it. `depth = 0` is the record alone;
`depth = 1`, the default, adds the neighbourhood; each further step nests `children` one
level deeper (an element's descendants, each with its own `children`).

```json
{
  "api": 0,
  "ref": {"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"},
  "record": {"id": "E-4V92381F", "kinds": {"exact": ["c4.component"]}, "name": "sync", "parents": ["E-3MCS7Q1A", "E-3MCS7Q1B", "E-3MCS7Q1C", "E-8JRH24SB"]},
  "neighbourhood": {
    "parents": [],
    "children": [],
    "ports": [{"ref": {}, "connections": [{"ref": {}, "peer": {}}]}],
    "templates": [{"of": {}, "root": {}}],
    "images": [],
    "invariants": [],
    "requirements": [{"ref": "R-EY9YGQ5V", "uri": "pernocta://requirement/R-EY9YGQ5V"}],
    "code": [{"binding": "python:quakelog.sync", "resolves": "yes", "locations": []}]
  },
  "findings": []
}
```

- **`record`** is the record's table as its file holds it, read as JSON: the shape the
  JSON Schemas in [`schemas/v1/`](schemas/v1/) describe. Absent fields are left out.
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
  "api": 0,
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
{"api": 0, "items": [{"id": "E-3MCS7Q1A", "record_type": "element", "context": "model", "path": "quakelog.cli_sync", "name": "cli_sync"}], "next": "E-4V92381F"}
```

`next` is the cursor for the following page, or `null` after the last. `record_type` is
one of the model's record types, `requirement`, `kind`, `type` or `domain`. Kinds, types
and domains are listed by name, from the project, its packs and the core, with their
`owner` (`null` for the core) and `description`. Requirements, which belong to the
project and not to a template context, are listed with their `title`, and only in the
`model` context.

### 4.5 `format`

Rewrites the project's model and template files in canonical form (record-format §5);
records are unchanged. With `check_only`, writes nothing.

```json
{"api": 0, "rewritten": ["model/ports.toml"], "canonical": false}
```

`canonical` says whether every file already was. Raises `ProjectLoadError` if the model
can't be loaded.

### 4.6 `lock` and `packs`

```json
{"api": 0, "changed": true, "locked": [{"id": "c4", "version": "0.1.0", "hash": "sha256:…"}], "findings": []}
```

```json
{"api": 0, "packs": [{"id": "c4", "range": "*", "locked": "0.1.0", "installed": ["0.1.0"], "current": true}]}
```

`packs` lists each pack the project lists or needs; `range` is `null` for a pack needed
only by another, and `locked` is `null` for one not in the lock.

### 4.7 `read_resource`

```json
{"api": 0, "uri": "pernocta://element/E-4V92381F", "mime_type": "application/json", "text": "{…}"}
```

`read_resource(uri, media_type=None)`: `media_type` asks for another form of a resource.
`text/html` renders a requirement's body (without its front matter or the generated
block's markers) with raw HTML escaped, links checked, and each heading's `id` its slug
(record-format §7.3), for frontends that show it without a Markdown library
([ADR 0024](../decisions/0024-web-app.md) §7). Asking for a resource's own type returns it
as without; anything else is a `UsageError`.

## 5. Resources

What MCP exposes as resources, and any frontend can read through `read_resource`:

| URI | Content | Type |
|---|---|---|
| `pernocta://element/{id}`, `pernocta://port/{id}`, `pernocta://connection/{id}`, `pernocta://invariant/{id}`, `pernocta://view/{id}` | `get` at depth 1 | `application/json` |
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
{"api": 0, "id": "R-RQ3YNQSJ", "file": "requirements/R-RQ3YNQSJ-fetch-a-time-window-of-events.md"}
```

Raises `UsageError` for a title that is empty or more than one line, or a `kind` §7.1
doesn't define; `UnknownReference` for a `parent` that isn't a requirement; and
`ProjectLoadError` if the project can't be loaded. Editing a requirement is editing its
file (§1: agents have their own tools for that); its block is pernocta's (§4.5).

### 4.9 `create`, `update` and `remove`

The model's records are written through three operations: elements, ports, connections,
invariants and views (a project's own kinds and types, later). Each loads the project, makes the change in memory, and checks the changed project
before writing anything (§7).

- **`create(record_type, fields, context)`** adds one record. `fields` is its table in the
  shape `get` returns as `record` (§4.3; the JSON Schemas in `schemas/v1/`), without an
  `id`: pernocta assigns a new one, unused in the model and its templates. `context` is `model` or `custom` (the project's
  templates, ADR 0017); packs are never written.
- **`update(ref, set, unset)`** changes one record. Each field in `set` replaces that
  field's value whole: a list given is the new list, not an addition to it. Each name in
  `unset` removes a field, so it takes its default. The `id` can't change; a `name` can.
- **`remove(ref)`** removes one record. An element takes its ports with it, and the views
  of it, and a port its connections, since none of them can exist without their owner.
  Other views let go of a removed element: its boxes and list entries go, and its space
  stays empty (ADR 0022 §6); those views are listed in `updated`. Anything else that
  refers to the record (children's `parents`, invariants, `templates` entries,
  connections of other ports) makes the removal refused, naming each reference, so
  nothing is left dangling silently.
- **References in fields** may be given in any form §3 accepts, and are written as IDs:
  an element's `parents`, a port's `element`, a connection's `from` and `to`, an
  invariant's `from`, `to`, `within` and `unless_through`, a view's `of`, `elements`,
  `expanded`, `hidden` and `instances` and its boxes' `element`, and a `templates`
  entry's `root`. A `templates` entry's `of` is a
  template reference (`custom:E-…`, `<pack>:E-…`).

```json
{
  "api": 0,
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

Writes an instance of a template in one step (ADR 0017 §2): an instance root called
`name`, with `parents`, following the template root `template` (a template reference,
`custom:E-…` or `<pack>:E-…`, to an element with no parents in its context); and an image
of each of the template's records, the ones the template checks count: its elements, their
ports, the connections between those ports, and the invariants over them.

- **`assign`** maps parts of the template to existing records, which become their images,
  so an instance can be written around elements that exist already (structure-format
  §3.2). A part is a template reference, an ID in the template's context, or a path from
  the template root (`caller`, `caller.part`, `caller:out` for a port). An assigned element
  gains the images of its template parents as parents; an assigned port must be on the
  right element with the same direction, and an assigned connection between the right
  ports, or the call is refused.
- **Everything else is created,** copied from the template: names, kinds, types, `phase`,
  `affected_by` (its ports mapped to their images) and `attrs`. Invariants are copied as
  strong as their templates (ADR 0017 §6), without the template's `satisfies`.
- **Every image gets a `templates` entry** (`{ of, root }`, and `{ of }` on the instance
  root), so the instance is checked against its template. With `copy`, none does: the
  records are a starting point that keeps no link.
- `context` is where the instance is written: `model`, or `custom` for a meta-template.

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
{"api": 0, "fetched": ["python"], "present": [], "source": "tree-sitter-language-pack 1.22.1"}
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
{"api": 0, "id": "python", "version": "0.1.0", "path": "/…/pernocta/packs/python/0.1.0", "replaced": false, "already": false, "hash": "sha256:…"}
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
{"api": 0, "revision": 4, "loadable": true, "files": ["../src/quakelog/extra.py", "model/elements.toml"],
 "added": [], "changed": [{"id": "E-4V92381F", "record_type": "element", "context": "model", "path": "quakelog.sync"}], "removed": [],
 "findings_added": [], "findings_resolved": [], "problems": []}
```

- **`files`** are the files that changed, relative to `pernocta/` (code as `../src/…`),
  or absolute outside the project (the packs directory). **`added`, `changed` and
  `removed`** are records, of the model, the project's templates, and requirements; the
  findings are compared without lines, as for writes (§4.9). The first revision, 1, is
  the first load, with nothing listed.
- **A project that stops loading** gives a revision with `loadable: false` and its
  `problems`, once until they change; operations meanwhile raise `ProjectLoadError`, and
  a client keeps showing what it had. The next good load is compared with the last good
  one.
- **`refresh()`** looks for changes now, and returns the new revision, if there is one.
  **`revision()`** returns the current one. **`changes(since)`** returns the revisions
  after `since`, with `current`; a client so far behind that the session no longer has
  them (it keeps the last 1000) gets `"reset": true` and reloads what it shows.
- **`watch(stop)`** yields revisions as files change, until the `threading.Event`
  `stop` is set. It watches exactly what the last load read: the directories it listed,
  and those holding the files it read or checked (so never `.git` or a virtual
  environment), plus the grammar cache; when a load reads new directories, they are
  watched too. Events are gathered until `step_ms` pass without one, and once a second it
  also looks for changes nothing signalled. It uses `watchfiles`. A session is not
  thread-safe (§2): while it watches, use it from the watching thread only.

### 4.14 Kinds, types and domains

`get` of a registry name gives, as `record`, its table as its file holds it (record-format
§3.6, §3.7, §3.10; for the core's own names, `unit`, `data`, `trigger`, `any` and
`nothing`, only a name and a description), and as `neighbourhood`:

| For | Neighbourhood |
|---|---|
| every name | `origin` (`owner`, `version`, `file`, `line`; all `null` for the core) and `uses`: each place that names it, as `{by, owner, location}`, where `by` is a reference object to the record that uses it (an element, a port, a kind's `refines`, …) or `null` (the configuration's `[conventions.kinds]`) |
| a kind | `sorts`; `refines`, `refined_by`, `includes`, `included_by` and `ancestors` (every element kind's include `unit`); `attrs`, as declared and inherited, with `type`, `default` and `declared_by`; and `icon`: `{uri, from}`, `from` being the kind whose icon it is, or `null` |
| a type | `refines`, `refined_by`, and `definition` |
| a domain | `capabilities`, those `implemented` by its pack's code, `grammar`, and `unusable`: why its bindings can't be checked, if they can't (D9) |

**Writing them.** The project's own kinds and types, named `custom.…`, are written with
`create`, `update` and `remove` (§4.9) as `kind` and `type`, keyed by `name` rather than
an ID, and only in the model. A name never changes, since records refer to it by name.
Removing one that is used is refused with `InvalidChange`, naming each use. A pack's
names, the core's, and domains are never written.

### 4.15 Views and scenes

What a view draws and how is [ADR 0021](../decisions/0021-views-and-scenes.md); how it is
laid out, [ADR 0022](../decisions/0022-layout.md). Elements without a stored box are
placed in a read scene without writing (and marked `provisional`), pushing what they land
on; overlaps that stored boxes don't make yet fall back, and the scene's `problems` say
why, until the view is laid out again.

- **`scene(view, mode, reveal)`** gives the view computed into positioned shapes, as
  `{"api": 0, "scene": {…}}`: `view`, its `name`, `of` (the element it is of, as
  `{element, path}`, or `null`), `names` (the paths of elements the scene mentions without
  drawing them: badges' parents and outside ends), `mode` (`centered` or `focused`; the default is
  `centered` for a view of an element), `revision`, and `boxes`, `regions`, `outlines`,
  `ports`, `edges`, `fallbacks`, `problems` and `metrics`, as ADR 0021 §7 lists them, and
  `style`: pixels per grid unit (`grid`), the labels' `font` and `label_size` in pixels,
  and in grid units the label's band (`header`), the `padding` and the `icon`'s size.
  Boxes come in drawing order: each after the boxes it is inside. Labels are measured with
  the font's advance widths, without kerning or ligatures (ADR 0024 §6).
  Coordinates are grid units (ADR 0022 §1). Each box has its `rect` in the scene, its
  `stored` rectangle relative to its container, its `label`, `kinds`, `icon`
  (`pernocta://icon/{kind}`), `frame`, `collapsed`, `provisional`, `grown`, `revealed`,
  and `badges`: `findings` (counts by severity), `lifecycle_status`, `templates`,
  `requirements`, `elsewhere` (parents the view doesn't draw, instance roots and the
  element the view is of aside) and
  `also_in` (a fallback's other parents). Each edge has its `connections` and `count` (a
  bundle has several), `from_port` and `to_port` (`null` at a collapsed place), `route`,
  `dotted` (the range of route points drawn dotted, or `null`) and `end` (`{point,
  element}` for an end leading outside the view). Each port has its `side` (`left`,
  `right`, `top` or `bottom`, whichever faces its connections) and `point`. `reveal` expands the ancestors of these
  elements in this scene only.
- **`enter(ref)`** returns `{view, created, write}`: the element's primary view, or the
  root view (`view:root`) without a `ref`. It creates the view if there is none, with
  `depth = 1` and, for an element, `primary = true`, laid out and stored at once.
- **`place(view, moves, mode)`** moves boxes: `moves` maps elements to their new
  top-left corners in the scene drawn in `mode`. Positions are made relative to their
  containers and kept inside them; moving a box in a cluster moves the cluster. It
  returns a `WriteResult`.
- **`follow(view, refs)`** says where to go from `view` to see `refs`: `{view, enter,
  reveal, highlight, same}`. `same` is true when `view` draws them already; else `view`
  is the primary view of the nearest element containing the current view's element and
  them (or the root view), or, if that element has no primary view yet, `enter` names it.
  It reads only.
- **`layout(view, scope)`** lays the view out again (or only the elements in `scope`), and
  writes the boxes.
- **`create(…, view, at)`** places a new element in `view` (adding it to `elements` unless
  the view's depth draws it), at `at` in that view's scene; without `view`, in its
  parent's primary view, or the root view for a top-level element (ADR 0021 §5). The
  view is written in the same write, and listed in `updated`.

## 6. Errors

All errors derive from `api.PernoctaError` and have a JSON form,
`{"api": 0, "error": {"type": …, "message": …}}`, with more keys where a type has them:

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

The MCP server (phase 2) is a thin layer over a session:

- **Tools** map to operations (§4), each with an input schema from its parameters and an
  output schema from its result. Read-only operations are annotated as such; writing ones
  aren't, so hosts can ask before they run.
- **Resources** are §5's URIs, listed through `list` and offered as URI templates.
- **Prompts** (`scope-change`, `review-drift`) are text that uses the tools; they need
  nothing more from this API.
- **The project** is found from the client's roots if it offers them, otherwise the
  server's working directory, overridable by an argument.
- **Results stay small:** `depth` and pagination bound them, and the summary gives an
  agent the gist without the whole JSON.

## 9. Over HTTP

`pernocta serve` ([ADR 0023](../decisions/0023-ui-server.md), cli.md §5.9) serves the web
app and this API on `127.0.0.1` (port 8081 by default), from one session whose work runs on
one worker thread, a piece at a time.

- **Operations:** `POST /api/v0/<operation>` with `Content-Type: application/json` and the
  operation's parameters as a JSON object, by their names in §4; the answer is the result's
  JSON. The operations offered are `check`, `get`, `list`, `resolve`, `scene`, `enter`,
  `place`, `follow`, `layout`, `create`, `update`, `remove`, `use_template`,
  `new_requirement`, `read_resource`, `revision` and `changes`. Writes take no `actor`: the
  server's is the person running it (§7). In JSON, a point (`at`, and each value of
  `place`'s `moves`) is `[x, y]`.
- **Status codes:** 200 with a result; with an error's JSON (§6), `UsageError` 400 (also an
  unknown parameter, a missing one, one of the wrong type, or a body that isn't a JSON
  object), `UnknownReference` 404 (also an operation the server doesn't offer),
  `AlreadyExists`, `StaleWrite` and `InvalidChange` 409, `ProjectLoadError` 503, anything
  else 500 (`InternalError`, logged by the server). Refusals (below) have the type
  `Refused`.
- **Refusals:** a `Host` other than `localhost:<port>` or `127.0.0.1:<port>`, or an `Origin`
  other than the server's own, is refused with 403; an operation without
  `Content-Type: application/json`, with 415. No CORS headers are sent.
- **Events:** `GET /api/v0/events?views=<ref>,…&mode=<mode>&since=<revision>` is a
  Server-Sent Events stream. Each event's `id` is a revision number, and its data JSON:
  - `revision`: a revision (§4.13), every one after `since` (or after the `Last-Event-ID`
    the browser sends when it reconnects), else first the current one; a client further
    behind than the session remembers gets `{"api": 0, "reset": true, "current": n}`.
  - `scene`: for each view in `views`, after the revisions that change its scene, the
    difference from the scene this stream last sent for it, drawn in `mode` (the view's
    default if none). The first is the whole scene. A view that is removed sends
    `{"view": "V-…", "removed": true}`, and nothing more.
  - `: keepalive`, a comment line, every 15 seconds.

  `views` are references (§3) to views; one that isn't is a 400 or 404 before the stream
  starts. To follow other views, a client opens another stream.
- **Scene differences:** a difference has the scene's `view`, `revision` and `mode`, `full`,
  and for each of `boxes`, `ports`, `edges`, `regions` and `outlines`, `{"set": […],
  "remove": […]}`, with `"order": […]` when the order of its items changed: boxes are keyed
  by `element`, ports by `port`, outlines by `instance`, edges by their `connections` and
  regions by their `boxes` (lists of IDs). `set` adds items or replaces those with the same
  key, `remove` lists the keys taken away, and `order` lists every key in drawing order.
  `name`, `of`, `fallbacks`, `problems`, `metrics`, `names` and `style` are sent whole. `pernocta.views.diff.apply`
  applies one, as a client does.
- **Schemas:** [`schemas/api/v0/api.schema.json`](schemas/api/v0/api.schema.json) describes
  the results and events above, one `$defs` entry each (ADR 0024 §4), from
  `pernocta.api.schemas`; regenerate it with
  `uv run python -m pernocta.api.schemas docs/spec/schemas/api/v0`.
- **Static files:** `/` is the web app's page, and `/app/` its files.
