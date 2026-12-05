# pernocta file formats, format 0.18.0

> **Status: draft, format 0.18.0 (2026-11-17).** This is the concrete format that ADRs
> [0001](../decisions/0001-source-of-truth.md), [0002](../decisions/0002-structure-format.md),
> [0003](../decisions/0003-ids.md), [0004](../decisions/0004-bindings.md),
> [0005](../decisions/0005-directory-layout.md),
> [0010](../decisions/0010-tool-written-model-files.md),
> [0013](../decisions/0013-ports-parents-isolation.md),
> [0014](../decisions/0014-packs.md), [0015](../decisions/0015-kinds-graphs-invariants.md) and
> [0016](../decisions/0016-connections-describe-themselves.md),
> [0017](../decisions/0017-templates.md),
> [0018](../decisions/0018-affected-by-lists-are-exact.md),
> [0019](../decisions/0019-lifecycle-status.md),
> [0020](../decisions/0020-reading-code.md),
> [0026](../decisions/0026-tree-model-and-instance-records.md),
> [0027](../decisions/0027-exported-diagrams-gui-paused.md),
> [0030](../decisions/0030-two-languages-import-edges-ci-gate.md) and
> [0033](../decisions/0033-descriptions.md) decided, revised by the 2026-10-14 review
> ([types.md §0](types.md#0-decisions-review-2026-10-14)). It covers model records,
> bindings, requirement files, project configuration, packs and integration manifests.
>
> Companion documents: [structure-format.md](structure-format.md) (the abstract model),
> [partial-knowledge.md](partial-knowledge.md) (sets and intervals) and
> [types.md](types.md) (type expressions, and what crosses a connection).
>
> A complete example is in [`examples/records/pernocta/`](examples/records/pernocta/): a
> slice of quakelog. pernocta's store loads it with no findings and re-renders every model
> file byte for byte (`tests/test_store_example.py`). With data-only stand-ins for its
> packs (`tests/packs/quakelog/`), every check runs on it end to end
> (`tests/test_end_to_end.py`). The TOML excerpts in §4 are copied
> verbatim from it, and a test checks that they stay so.

**Versions** ([ADR 0035](../decisions/0035-versions.md)): every file in this format says
its version, a semver string, and pernocta reads only its own (§10). Draft revision *N*
below is format `0.N.0`; files written before 0.17.0 carry no version and are not read.

**0.18.0 changes** ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §1–§2):
- Domains gain the capability `edges` (§3.10): the pack's code lists each file's imports. A
  domain with `edges` has `binding` too, since its imports name its bindings' symbols.
- A domain's `grammar` becomes `grammars`, a set (§3.10): the TypeScript pack reads `.ts`
  files with `typescript` and `.tsx` files with `tsx`.
- `pack.toml`'s `[code] api` is `"0.1.0"`, the pack API with `edges` (pack-api.md §10).
- `tools/migrate_0_18.py` migrated the repository's files.

**0.17.0 changes** ([ADR 0035](../decisions/0035-versions.md)):
- Every file in this format has `format = "0.17.0"`: model, template and pack data files
  after their header (C2), `pernocta.toml`, `packs.lock` and `pack.toml` as a key, and
  requirement files as the first key of their front matter (§7.1). A file with no version,
  or another, is not read. The header comments no longer name a version.
- `[code] api` in `pack.toml` is the pack API's semver version, `"0.0.0"`.
- The load rules that recognised earlier revisions (retired fields, `protocols.toml`, flat
  template files, `[plugins]`) are gone: such files have no version.

**Revision 17 changes** ([ADR 0034](../decisions/0034-vertical-slices-cli-first.md) §3):
- An invariant's `from`, `to`, `within` and `unless_through` may name `kind:<element kind>`,
  every element whose kinds definitely include that kind or one refining it, including
  elements added later (§3.8).
- A `no_path` path from a member of the invariant's sets back to the same member doesn't
  count: an invariant from a set to itself says its members are independent of one another.

**Revision 16 changes** ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §3):
- The core vocabulary gains the connection kind `requires` (§2.1): *a* needs *b* to be
  built, loaded or run. It arrives before the rest of ADR 0030, which checks it against
  the code's imports.

**Revision 15 changes** ([ADR 0033](../decisions/0033-descriptions.md)):
- Elements, ports, connections, views, types and invariants gain `description` (§3.1–§3.4,
  §3.7, §3.8), as kinds and domains have: prose for readers, which no check reads.

**Revision 14 changes** ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)):
- Views lose `boxes` and `instances` (§3.4): views keep no positions, and exporters draw
  them. A file that still has them is refused at load, naming the revision.

**Revision 13 changes** ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md)):
- Containment is a tree: `parent`, one `E-` ID, replaces `parents` (§3.1).
- A template is a directory of its context, `templates/<name>/`, referenced as
  `<owner>:<name>`; it has no root (§1, §3.5).
- An instance is an `instance` record, `T-`, in `instances.toml` (§3.5). `templates`
  entries are `{ of, instance }`; `root` is gone, and so are instance roots.
- `transient` (revision 12) is removed.
- Files that still use `parents`, `root` or `transient`, or flat template files, are refused
  at load, naming the revision. `tools/migrate_r13.py` migrated the repository's fixtures.

**Revision 12 changes** ([ADR 0025](../decisions/0025-transient-instances.md), removed by
revision 13):
- Elements gain `transient` (§3.1): on a template's root, whether its instances are drawn;
  on an instance root, overriding that.

**Revision 11 changes** ([ADR 0021](../decisions/0021-views-and-scenes.md),
[ADR 0022](../decisions/0022-layout.md); in progress with phase 3):
- Views gain `of`, `primary`, `depth`, `expanded`, `hidden` and `instances` (§3.4).
- `positions` are replaced by `boxes`, each a rectangle in grid units relative to its
  container. Old positions were absolute and partial; the example's `context` view
  dropped them, and its elements are placed provisionally until it is laid out.
- S4 covers every view field that names elements; S10 is new (§6).

**Revision 10 changes** ([ADR 0019](../decisions/0019-lifecycle-status.md),
[ADR 0020](../decisions/0020-reading-code.md); in progress with slice 2):
- Elements gain `lifecycle_status` (§3.1).
- Requirement files are loaded: their front matter and headings, links from `satisfies`,
  and the generated block, which `pernocta format` rewrites (§6, §7). The block shows an
  element's kinds when they are exact.
- A requirement's `references` and the links in its body are checked: a file that doesn't
  exist, or a heading a Markdown file doesn't have, is D7 (§7.4).
- Domains gain `grammar`, the Tree-sitter grammar their pack's code reads files with
  (§3.10); one that can't be loaded is K15 (§6).
- Bindings are checked against the code: D1 (names nothing), D4 (unmapped code), D8
  (ambiguous) and D9 (nothing can check it), with `[pack.<id>] include` naming the files a language pack reads (§6, §8).

**Revision 9 changes** ([ADR 0018](../decisions/0018-affected-by-lists-are-exact.md); the file format doesn't change):
- A written `affected_by` list is exact in the model: an output is affected by exactly the
  inputs it lists. An absent list says nothing. In templates, lists are upper bounds on
  their images' (§3.2, §3.5).
- So invariants can be definitely violated through elements (§3.8), parents' relations
  have a definite and a possible part (§3.9), and G7 is an error for a written list (§6).

**Revision 8 changes** ([ADR 0017](../decisions/0017-templates.md), the template parts):
- Templates: a project's `templates/` and a pack's are template contexts, holding element,
  port, connection and invariant records, referenced as `<owner>:<ID>` (§1, §2.1, §3.5).
- Elements, ports, connections and invariants gain `templates`, a set of
  `{ of, root }` entries saying what they are images of (§3.1–§3.3, §3.5, §3.8).
- Protocols are gone: the `protocol` record and `protocols.toml`, protocol values (§2.4),
  `protocol` and `role` on ports, and `protocol` and `message` on connections. A leftover
  `protocols.toml` is an error. G2 and G3 are retired (§6).
- A pack's `templates/` replaces its `protocols.toml` (§9.1).

**Revision 7 changes** ([ADR 0017](../decisions/0017-templates.md), its parts that don't
concern templates; templates and the removal of protocols follow in revision 8):
- Elements: `parents`, a set, replaces `parent`, so an element may have several parents;
  `kinds`, an interval of sets of element kinds, replaces `kind` (§3.1).
- Names are unique among each parent's children, and an element has a path through each
  parent; output shows the shortest (§2.1).
- A port is exposed by every element that contains its owner but not the other end of the
  connection (§3.9).

**Revision 6 changes** ([ADR 0016](../decisions/0016-connections-describe-themselves.md)):
- Connections hold their own payload `type`, and name the `message` they implement when
  they name a protocol; `carries.<message>` is gone (§3.3).
- Protocols list `messages` by name, like `roles`, and describe them in `message.<m>`
  tables `{ from, to, kinds, type }`; roles likewise in `role.<r> = { kinds }`, replacing
  `role_kinds.<role>`. `sync` is gone: waiting is a connection kind (§3.5).

**Revision 5 changes** ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md)):
- `kinds`, an interval of sets of connection kinds, replaces `kind` on ports, connections
  and protocol messages; `unknown` is no longer a value (§2.3, §3.2, §3.3, §3.5).
- `affected_by.<kind>`: one list per connection kind (§3.2).
- `kind` records gain `applies_to` and `includes`; `refines` becomes a set on `kind` and
  `type` records (§3.6, §3.7).
- Protocols gain `role_kinds.<role>` (§3.5).
- `invariant` (`invariants.toml`) replaces `isolation` (§3.8).
- `[conventions.kinds]` in `pernocta.toml` (§8).

**Revision 4 changes** ([ADR 0014](../decisions/0014-packs.md)):
- Packs replace plugins (§9): directories of the same records, plus a `pack.toml` manifest,
  icons, type sources, integration manifests and optional code.
- Names are checked against their file's owner: `custom` in a project, the pack's ID in a
  pack (§2.1). This replaces the rule that project names start with `custom.`.
- `kind` gains `icon`, `description` and `attrs.<key>` declarations (§3.6).
- New `domain` record, in packs only (§3.10). A binding scheme is a domain with the
  `binding` capability (§2.5).
- `pernocta.toml`: `[packs]` and `[pack.<id>]` replace `[plugins] enabled` and
  `[plugin.<id>]` (§8).
- New finding K1 for icons that aren't graphics-only SVG, and K2–K6 for how names from
  packs are used (§6). Interval bounds are checked when loading (§2.3).
- `<path>` in a type reference is relative to its owner's root (types.md §5).
- Pack ranges, resolution and `packs.lock` (§9.1, §9.5), with findings K7–K10.
- `[code] api` (§9.2); K11 and K12 for pack code ([pack-api.md](pack-api.md)).

**Revision 3 changes** ([ADR 0013](../decisions/0013-ports-parents-isolation.md)):
- Ports are one-way and single-typed: `direction`, `kind`, one `type`, and `affected_by` on
  producing ports, in place of `sends` and `accepts`.
- Connections and protocol messages gain `kind` (`trigger`, `data` or `unknown`).
- New `isolation` record, in `isolations.toml`, with the prefix `I-`.
- Only leaf elements bind to code. Ports owned by a parent are exposed; children's ports are
  exposed by derivation (§3.9).
- Protocol `refines` is optional: there are no core roots.

**Revision 2 changes:**
- `depends_on` removed: dependencies are ports and connections (types.md T-1).
- Connections gain `carries.<message>` (T-2), and protocol messages gain `type` (T-3).
- New `type` record and `types.toml`.
- Type sources replace contract elements ([ADR 0011](../decisions/0011-type-sources.md)).
- Names are snake_case and unique among siblings (T-6).
- JSON payload types are JSON Schemas (T-5).
- Literal strings, where they avoid escaping.

"Must" marks a requirement on files and tools; "error" and "finding" are defined in §6.

## 1. Files

```
pernocta/
  pernocta.toml                    # §8, hand-editable
  .gitignore                       # ".cache/"
  requirements/R-XXXXXXXX-slug.md  # §7, hand-editable
  model/                           # §2–§5, written by pernocta only
    elements.toml  ports.toml  connections.toml  instances.toml  views.toml
    invariants.toml  kinds.toml  types.toml
  templates/                       # the project's templates (§3.5), written by pernocta only
    <name>/                        # one directory per template
      elements.toml  ports.toml  connections.toml  instances.toml  invariants.toml
  types/                           # type sources pernocta writes (ADR 0011)
  icons/                           # SVG icons for the project's kinds (§3.6)
  packs.lock                       # pins the packs in use, written by pernocta (§9.5)
  .cache/                          # git-ignored, never read as input
```

| File | Record type | Records keyed by |
|---|---|---|
| `elements.toml` | `element` | `id` (`E-`) |
| `ports.toml` | `port` | `id` (`P-`) |
| `connections.toml` | `connection` | `id` (`C-`) |
| `instances.toml` | `instance` | `id` (`T-`) |
| `views.toml` | `view` | `id` (`V-`) |
| `invariants.toml` | `invariant` | `id` (`I-`) |
| `kinds.toml` | `kind` (project-local definitions) | `name` |
| `types.toml` | `type` (project-local named types) | `name` |

`domains.toml` (`domain` records, §3.10) exists only in packs. `templates/` holds one
directory per template of the project's template context (§3.5), named after it in
snake_case, with its element, port, connection, instance and invariant files in the same
form; views, kinds and types stay in `model/`.

- **Missing files** mean "no records of that type".
- **Shards.** A record type may instead be stored as several files in a directory named
  after the file: `model/elements/<shard>.toml`. A type must use either the single file or
  the directory, never both.
  - `<shard>` is the first *k* characters after the ID prefix (`elements/4K.toml` for
    k = 2), with *k* set in `pernocta.toml` (§8). Name-keyed types are never sharded.
  - The loader reads every shard. The writer places each record in the shard its key
    determines.
- **Shards** apply to `model/` only; a template's files are always single files.
- **Each model file contains records of its one type only**, as a TOML array of tables
  named after the type (`[[element]]`), after the fixed header comment and the format
  version (§5).

## 2. Common values

### 2.1 IDs, names and references

| Value | Grammar |
|---|---|
| ID | `^[EPCRVIT]-[0-9A-HJKMNP-TV-Z]{8}$`. The prefix must match the record type ([ADR 0003](../decisions/0003-ids.md); `T-` is an instance, ADR 0026) |
| Record name (`element`, `port`, `view`) | snake_case: `^[a-z][a-z0-9]*(_[a-z0-9]+)*$` |
| Registry name (kinds, types, domains) | Dot-separated snake_case segments: `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$` |
| Template record reference | `<owner>:<ID>`: a pack ID, or `custom` for the project, then the ID of a record in that owner's template context (§3.5), such as `custom:E-9T4FD3RD` |
| Template reference | `<owner>:<name>`: a template, a directory of that owner's template context (§3.5), such as `custom:usgs_fdsn_event` |
| Pack ID | One snake_case segment, not reserved (below) |
| Requirement reference | `R-XXXXXXXX` or `R-XXXXXXXX#<slug>`. The slug names a heading in that requirement (§7.3) |

**Registry names put the owner first.**
- The first segment is the pack that defines the name (`python.function`, `sql.database`,
  `c4.component`), or `custom` for the project's own (`custom.repository`).
- Single-segment names belong to the core or to the pack with that ID:
  - the core vocabulary ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §4): the types `any` and `nothing`, the element kind
    `unit`, the connection kinds `trigger`, `data` and `requires`, and the virtual input `unmodelled`
  - a pack's own ID, such as the domain `json` from the pack `json`
- **No pack may take a core name, `custom` or `path` as its ID**, so pack names never
  collide with the core's, the project's or the `path` binding scheme.
- **A file defines only names its owner owns** ([ADR 0014](../decisions/0014-packs.md) §3).
  A project's `kinds.toml` and `types.toml` define `custom` or `custom.*`;
  a pack's files define its ID or `<id>.*`. Anything else is an error.
- **Hierarchy is never inferred from a name.** `custom.repository` is a component because
  it says `refines` with `c4.component`, not because of how it's spelled.

The cost: all components can't be listed by name prefix; that takes a registry query. The
gain: names say who owns them, packs can't collide, and a pack's kinds and types line up
with its domains (`python.type`, `python.symbol`) and bindings (`python:…`).

**IDs are unique within a project,** across its model and its template context, so a bare
ID never names two things. A pack's template IDs belong to the pack and are always
qualified with its ID.

**Uniqueness:**
- element names are unique among each parent's children, and among top-level elements; in
  a template context, among each template's top-level elements
- port names are unique within their element
- view names are unique

Together these give every element one path of names, from the top down, and every port the
path of its element. The CLI and MCP can address `quakelog.event_store` (an element) and
`quakelog.event_store:upsert` (a port), as well as IDs. In a template context a path starts
with the template's name: `custom:E-6Q2CA7KX` is `call.caller`.

IDs are written in canonical upper case. Readers accept lower case and the Crockford
aliases on input (CLI and MCP arguments), but **files** must hold canonical IDs.

### 2.2 Absent means ⊤

A field that is not written has its default. For every set-valued, interval or type field,
the default is ⊤, "anything" ([ADR 0008](../decisions/0008-declarations-denote-sets.md)).
For an interval that means `[⊥, ⊤]`: anything is possible, and nothing is known. An absent
port type is not "accepts anything", which is written `{ exact = "any" }` (types.md T-11).
The writer never writes a field whose value equals its default, so each model has exactly
one canonical form.

### 2.3 Intervals

A field marked *interval* holds a model-level set as `[must, may]`
([partial-knowledge.md §3](partial-knowledge.md#3-representation-intervals-of-known-lower-and-upper-bounds)).
It is written as an inline table with these keys, in this order:

| Key | Meaning |
|---|---|
| `exact` | Both bounds are this value. Used **if and only if** `must = may` |
| `must` | Lower bound. Omitted when it is ⊥ |
| `may` | Upper bound. Omitted when it is ⊤ |
| `basis` | Why the interval is broad: `open` (an undecided design choice) or `external` (outside our control). Omitted when neither applies |

- `exact` excludes `must` and `may`.
- An interval with no bounds and no basis is ⊤, and is not written at all.
- `{ basis = "open" }` alone is valid: no knowledge, on purpose.
- **The bound values depend on the field:**
  - type fields (port `type`, connection `type`) hold type expressions
    ([types.md §2](types.md#2-type-expressions))
  - version fields hold version values (§2.4)
  - `kinds` fields hold **sets of kind names**, as inline arrays:
    `{ exact = ["data", "trigger"] }`, or `{ must = ["data"], may = ["data", "trigger"] }`.
    `must` must be within `may`. Absent is `[∅, ⊤]`: no kind is known, and any is possible
    ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §2). Element `kinds` hold
    element kinds, and all others connection kinds
- **Kinds are closed world:** a thing has the kinds its interval allows, closed upwards,
  and no others. `{ exact = ["trigger"] }` is a plain trigger. `must` is the meaning a thing
  has at least, `may` the meaning it has at most.
- **Where one record's kinds bound another's,** as a port's bound its connections', the
  bounded interval must lie within the bound's: every set of kinds it allows includes the
  bound's `must` and is included in its `may`, both closed upwards
  ([ADR 0017](../decisions/0017-templates.md) §4). A more specific kind adds meaning, so it
  lies outside an upper bound that doesn't list it: a port of `{ exact = ["trigger"] }`
  doesn't take a kind refining `trigger`. A port that does says `{ must = ["trigger"] }`
  and leaves `may` open.
- The writer stores each value's canonical rendering, which is how "`must = may`" is
  decided.

### 2.4 Version values

- **Version values** (element `version`, `language_version`) are `<scheme>:<range>`, for
  example `semver:>=2.0.0 <3.0.0` or `pep440:>=2.7`. The scheme is a domain with the
  `version_scheme` capability (§3.10), and the range syntax is its pack's.

### 2.5 Bindings

```
binding  = "path:" glob | domain ":" symbol
glob     = path segments separated by "/", relative to the project root; no leading "/",
           no "." or ".." segments. "*" matches within one segment, "**" matches any number
           of whole segments, "?" matches one character.
symbol   = the domain's canonical symbol text, defined by its pack (opaque to the core)
```

- `domain` is a domain that declares the `binding` capability (§3.10), normally a language
  pack's ID. It is never `path`.
- Examples: `path:src/quakelog/**`, `python:quakelog.store:EventStore`,
  `cxx:engine::state::Store`.
- A glob matches files git doesn't ignore: what git tracks, and untracked files outside
  its ignore rules (`.gitignore`, `.git/info/exclude`, `core.excludesFile`). `.git` is
  never matched. The same holds for every glob pernocta matches against the project's
  files, such as a language pack's `include` (§8). Outside a git work tree, or when the
  project root is itself ignored, nothing is left out but `.git`. This is a first measure
  (2026-11-13): which files are source may later come from language packs.
- Resolution follows [ADR 0004](../decisions/0004-bindings.md).

## 3. Record types

Columns:
- **Kind:** `string`, `name` (§2.1), `id` (a reference to that record type),
  `interval`, `type` (a type expression), `set` (an array whose order carries no meaning;
  the writer sorts it), `list` (an array whose order matters), `int`, `bool`.
- **Req.:** required.
- **Field order** in the tables is the canonical order (§5).

### 3.1 `element`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `E-` ID | yes | |
| `kinds` | interval of element kinds | | What the element is: `kind`s whose `applies_to` includes `element` (from packs or `kinds.toml`), as an interval of sets (§2.3). Default `[∅, ⊤]`. Every element is a `unit`, whatever its kinds say |
| `name` | name | yes | Unique among each parent's children |
| `parent` | `E-` id | | The containing element: containment is a tree ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md) §1). Absent means top level. Must not form a cycle |
| `lifecycle_status` | `proposed`, `planning`, `requirements_analysis`, `design`, `implementation`, `testing`, `deployment`, `maintenance`, `deprecated` or `decommissioned` | | The stage the element is at ([ADR 0019](../decisions/0019-lifecycle-status.md)), set like any field. Absent: not stated |
| `language` | registry name | | Implementation language: a domain that a pack declares with the `binding` capability (§3.10), normally the language pack's ID |
| `language_version` | interval of versions | | Versions of `language` the element works with |
| `version` | interval of versions | | The element's own version, typically for externals and libraries |
| `phases` | set of `build`, `load`, `run` | | When the element exists or runs. Absent means all |
| `binds` | set of bindings | | Code the element is bound to (§2.5). **Leaf elements only**: a parent's code is its children's ([ADR 0013](../decisions/0013-ports-parents-isolation.md)) |
| `satisfies` | set of requirement references | | Requirements, or sections of them, this element satisfies |
| `templates` | set of `{ of, instance }` | | What the element is an image of (§3.5): the template record, and the instance (`T-`) the image belongs to |
| `description` | string | | What it is for, in a sentence or two (ADR 0033). Nothing checks it; an image starts with its template record's |
| `attrs.<key>` | per kind | | Kind-defined attributes, written as dotted keys |

Dependencies are not an element field. They are ports and connections: a `requires`
connection from the dependant to the provider (types.md T-1,
[ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §3). Glue code that belongs to no child (wiring, a
`main`) is modelled as a child element of its own.

### 3.2 `port`

A port has one job, in one direction (types.md T-4): it either produces or consumes, with
one type. Its `kinds` bound the connections it can take part in.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `P-` ID | yes | |
| `element` | `E-` id | yes | The element that owns the port: a leaf, or a parent during top-down modelling (§3.9) |
| `name` | name | yes | Unique within its element |
| `direction` | `produces` or `consumes` | yes | |
| `kinds` | interval of connection kinds | | The kinds of connection this port can take part in (§2.3). Default `[∅, ⊤]` |
| `type` | interval of types | | What the port can produce or consume. Default `[⊥, ⊤]`: nothing known (types.md T-11); a port that accepts anything says `{ exact = "any" }`. A pure trigger has type `nothing` |
| `templates` | set of `{ of, instance }` | | What the port is an image of (§3.5) |
| `description` | string | | What it is for, in a sentence or two (ADR 0033). Nothing checks it; an image starts with its template record's |
| `affected_by.<kind>` | set of `P-` ids and `unmodelled` | | Producing ports only. Per connection kind: the inputs (consuming ports of the same element, or for a parent's own port, of the parent or any element inside it) along which paths of that kind continue to this output, and `unmodelled` for anything the model doesn't show. **A written list is exact** ([ADR 0018](../decisions/0018-affected-by-lists-are-exact.md)): the output is affected by exactly the inputs it lists, and `[]` means none, a constant. **For each kind, an absent list says nothing**: the output is affected by some of the element's inputs and `unmodelled`, perhaps all. In a template, a list is an upper bound on its images' lists (§3.5). A dotted kind name is quoted: `affected_by."concurrency.wait"` |
| `attrs.<key>` | per kind | | Attributes the port's kinds give meaning to |

### 3.3 `connection`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `C-` ID | yes | |
| `from` | `P-` id | yes | A producing port |
| `to` | `P-` id | yes | A consuming port |
| `kinds` | interval of connection kinds | | Which kinds' graphs the connection is an edge of (§2.3). Must lie within both ports' kinds. Default `[∅, ⊤]` |
| `type` | interval of types | | What *actually* crosses the connection (types.md §1). Must lie within the producing port's type, and is graded against the consuming port's. Default `[⊥, ⊤]` |
| `phase` | `build`, `load` or `run` | | When the connection is used. Absent means any |
| `templates` | set of `{ of, instance }` | | What the connection is an image of (§3.5). A connection without one is a custom connection that no template constrains |
| `description` | string | | What it is for, in a sentence or two (ADR 0033). Nothing checks it; an image starts with its template record's |
| `attrs.<key>` | per kind | | Attributes the connection's kinds give meaning to |

Connections always join two ports, from a producing one to a consuming one. There is no
form that joins elements directly ([ADR 0010](../decisions/0010-tool-written-model-files.md)).
A request and its response are two connections. A reply that can succeed or fail is one
connection whose type covers both outcomes ([ADR 0016](../decisions/0016-connections-describe-themselves.md)).
Which response answers which request is not recorded in v1.

### 3.4 `view`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `V-` ID | yes | |
| `name` | name | yes | Unique among views |
| `of` | `E-` id | | The element the view is of ([ADR 0021](../decisions/0021-views-and-scenes.md) §1). Absent: the view is of no element. Whether it is drawn centered or focused is a frontend's choice, not the record's |
| `primary` | bool | | The view entering `of` opens (ADR 0021 §3). Default `false`; at most one per element (S10) |
| `depth` | int ≥ 0 | | How many levels below `of` are drawn; without `of`, below the top of the model (the view named `root` has `depth = 1`). Default 0: only what `elements` lists |
| `elements` | set of `E-` ids | | Elements drawn, besides those `depth` draws: the curated base |
| `expanded` | set of `E-` ids | | Drawn elements whose children are drawn too, below the depth |
| `hidden` | set of `E-` ids | | Elements not drawn, with everything below them, unless `elements` lists them |
| `description` | string | | What the view shows, in a sentence or two (ADR 0033) |

What a view draws, in order: what `elements` lists; the descendants of `of` (or of the top
of the model) down to `depth` levels; the children of `expanded` elements, also of those
expansion draws; then without `hidden` elements and what is below them, except what
`elements` lists. `of` itself isn't among them. Views keep no positions: exporters draw
them ([ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)).

### 3.5 Templates and `instance`

A template is ordinary structure that other structure follows ([ADR 0017](../decisions/0017-templates.md),
[ADR 0026](../decisions/0026-tree-model-and-instance-records.md)): elements, their ports, the
connections between them, and invariants over them.

**Template contexts.** Templates live apart from the model, in a context of their own:
- the project's `pernocta/templates/`, referenced as `custom:<name>`
- a pack's `templates/` (§9.1), referenced as `<pack>:<name>`

A context holds one directory per template, named after it in snake_case, with `element`,
`port`, `connection`, `instance` and `invariant` files in the same fields and canonical
form as the model's. A template has no root: its top-level elements are its
**participants**, and their images may be anywhere in the model. A template's records stay
within it: an element's parent, a port's element, a connection's ports and an invariant's
references are records of the same template (an error otherwise, at load). Records are
referenced as `<owner>:<ID>`, and IDs are unique across an owner's templates.

Template elements have no `binds`, are never planned, orphaned or unmapped, and form graphs
of their own: the model's invariants never see them. Inside a context only definite
errors are reported (§6), since templates are general on purpose. For example, the
project's template of the USGS service, `templates/usgs_fdsn_event/elements.toml`, a client
and a server:

```toml
[[element]]
id = "E-9T4FD3RC"
name = "client"

[[element]]
id = "E-9T4FD3RD"
kinds = { must = ["c4.software_system"] }
name = "server"
```

**Instances.** One use of a template is an `instance` record:

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `T-` ID | yes | |
| `template` | template reference | yes | The template, `<owner>:<name>` (§2.1) |

Every record that follows a template in that instance says so in its own `templates`, with
an entry `{ of, instance }`: the template record it is an image of, and the instance. The
example's instance of the USGS template, and the USGS service as its server:

```toml
[[instance]]
id = "T-5WQX2E9N"
template = "custom:usgs_fdsn_event"
```

```toml
[[element]]
id = "E-85SYEMAH"
kinds = { exact = ["c4.software_system"] }
name = "usgs_event_service"
version = { must = "semver:2.8.1", may = "semver:>=2.0.0 <3.0.0", basis = "external" }
templates = [
  { of = "custom:E-9T4FD3RD", instance = "T-5WQX2E9N" },
]
```

An element may follow several templates, and the same one several times, through different
instances. Here `sync` is the callee in one call instance and the caller in two, and stays
where it is, in `quakelog`:

```toml
[[element]]
id = "E-4V92381F"
kinds = { exact = ["c4.component"] }
name = "sync"
parent = "E-8JRH24SB"
binds = [
  "python:quakelog.sync",
]
satisfies = [
  "R-EY9YGQ5V",
]
templates = [
  { of = "custom:E-6Q2CA7KX", instance = "T-3MCS7Q1B" },
  { of = "custom:E-6Q2CA7KX", instance = "T-3MCS7Q1C" },
  { of = "custom:E-6Q2CA7KY", instance = "T-3MCS7Q1A" },
]
```

**Rules of the mapping** (ADR 0026 §2), checked entry by entry (findings M1–M3, §6):
- `of` names a record of the same type, which must be part of the template the instance
  follows (an error otherwise).
- Within an instance, each template record has exactly one image: none is a warning (the
  instance is incomplete, P9), two or more an error.
- An image is in its template's place: the image of a template element with a parent is a
  child of that parent's image; a port is owned by the image of its template's element, in
  the same `direction`; a connection joins the images of its template's ports. The images
  of participants may be anywhere.
- Extra children, ports and connections are allowed.
- A template may not follow itself, directly or through other templates.

**Conformance** (ADR 0017 §3–§6; findings G5–G8, §6): every interval of an image lies
within its template's (kinds as in §2.3, types by containment); an output's `affected_by`
relation lies within its template's, the template's `unmodelled` admitting inputs that
image nothing; an invariant's copy is at least as strong as its template: the same shape,
the template's kind or a broader one, at least the images of its `from`, `to` and
`within`, and at most the images of its `unless_through`. Graded as in partial-knowledge
§5.

**Using a template** writes an instance record and an image of each template record, with
`templates` entries to conform to it, or a copy without either as a starting point.
Sequences of a template's connections are deferred (§11).

### 3.6 `kind`

Packs provide most kinds. A project defines its own in `kinds.toml`.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the owner's namespace (§2.1) |
| `applies_to` | set of `element` and `connection` | | What the kind describes. Absent means both |
| `refines` | set of kinds | | The kinds it refines. Element kinds refine `unit` implicitly; connection kinds may be roots |
| `includes` | set of kinds | | Kinds that are this kind, listed from here: a named union of kinds this owner may not own. It holds only in the registry that loads it |
| `icon` | path | | An SVG file, relative to the owner's root: the pack's directory, or the project root (`pernocta/icons/…`). It must be graphics only (§9.3) |
| `description` | string | | |
| `attrs.<key>` | `{ type, default }` | | An attribute this kind gives meaning to. `type` is a type expression; `default`, if present, is an attribute value (a scalar or an interval) for elements that omit it |

For example:

```toml
[[kind]]
name = "testkit.queue"
applies_to = [
  "element",
]
refines = [
  "testkit.component",
]
icon = "icons/queue.svg"
description = "Holds messages until they are taken."
attrs.capacity = { type = "testkit.count", default = 16 }
attrs.ordered = { type = "testkit.flag" }
```

Kinds form hierarchies through `refines` and `includes`: a thing of kind *x* is also every
kind *x* refines, and every kind that includes *x* (ADR 0015 §1). A kind inherits the
`attrs.*` declarations of all of them: one attribute declared by several must satisfy all
their types, and conflicting defaults are an error unless the kind declares its own
(ADR 0015 §8). Checking elements' `attrs.*` against these declarations comes with the
graded checks. Roles and verification hooks are deferred (§11).

### 3.7 `type`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the owner's namespace (§2.1) |
| `refines` | set of type names | | For an abstract type: the named types it refines |
| `definition` | type | | For an alias: the type expression it stands for |
| `description` | string | | What its values are, in a sentence or two (ADR 0033) |

A type with a `definition` is an alias, and has no `refines`. One without is abstract: a
name in the hierarchy of payload types, refining any number of others.

### 3.8 `invariant`

A property of paths in one connection kind's graph
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §6). A connection is an edge of
kind *k*'s graph when its kinds include *k* or a kind that refines it; a path passes
through an element from an input to an output whose `affected_by.<k>` lists it. Invariants
are never filtered by type.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `I-` ID | yes | |
| `kind` | connection kind | yes | The graph |
| `shape` | `no_path` or `no_cycle` | yes | |
| `from` | set of members | for `no_path` | No path may start at one of these and end at another in `to` |
| `to` | set of members | for `no_path` | |
| `within` | set of members | for `no_cycle` | No path among these may return to where it started |
| `unless_through` | set of members | | Paths through one of these are allowed |
| `satisfies` | set of requirement references | | Requirements the invariant formalises |
| `templates` | set of `{ of, instance }` | | The template invariant this one is a copy of (§3.5) |
| `description` | string | | Why it must hold, in a sentence or two (ADR 0033). Nothing checks it; a copy starts with its template's |

A **member** is an element (with its descendants), as an `E-` ID; a port, as a `P-` ID; or
`kind:<element kind>`, standing for every element whose `must` kinds include that kind or
one refining it, including elements added later ([ADR 0034](../decisions/0034-vertical-slices-cli-first.md) §3). An element that only may have the
kind isn't selected. A kind no pack or project defines is D7.

- `no_path` is isolation: over `trigger` "A does not cause B", over `data` "B is
  independent of A". With `unless_through` it is `only-via`. A path from a member back to
  the same member doesn't count, so `from` and `to` naming the same set say its members are
  independent of one another: over `requires`, "no slice requires another"
  (`from = ["kind:custom.slice"]`, `to = ["kind:custom.slice"]`).
- `no_cycle` over a waiting kind is deadlock freedom.

**How an invariant is checked** (finding G10, §6). Paths run over ports: along a
connection that is definitely or possibly an edge of the kind's graph, and through an
element from an input to an output. A step through an element is definite along an entry
of the output's written `affected_by` list for the kind, or for a kind refining it (lists
are exact, [ADR 0018](../decisions/0018-affected-by-lists-are-exact.md)), and possible from any input where the output has no list. An
input a parent owns may reach every output its children provide, possibly (§3.9). Paths
through `unless_through` don't count. Then:
- **No path:** the invariant holds.
- **A path of definite connections and definite steps:** it is violated (error).
- **Any other path:** it may be violated (warning).

In a template context, lists are upper bounds, so every step through an element is only
possible there.

The finding shows the shortest such path. Inside template contexts only violations are
reported (§3.5).

### 3.9 Ports of parents (derived)

A port is stored once, with one owning `element`. Which other elements expose it is derived,
never stored:

- **For a connection between ports owned by A and B,** the port on A is exposed by the
  ancestors of A strictly below the lowest common ancestor of A and B
  ([ADR 0013](../decisions/0013-ports-parents-isolation.md) §4). Likewise for B.
- **A child's unconnected ports are exposed by no parent.**
- **A port a parent owns directly is always exposed by that parent,** even when
  unconnected. It is reported as not yet delegated to a child (S7).
- **A parent's input-to-output relation is composed, per connection kind,** from its
  children's `affected_by.<kind>` lists along their internal connections of that kind.
- **A port a parent owns directly takes part in that composition** as follows. As an output,
  its `affected_by` list holds if it has one (finding S9), naming consuming ports of the
  parent or of elements inside it by ID. Without a list, every input of the parent and
  `unmodelled` may affect it. As an input, it may affect every output of the parent that
  the children provide. Delegating the port to a child replaces this with the child's
  list.
- **The relation has a definite and a possible part.** An input is definitely in an
  output's relation along a path of definite connections and written list entries, which
  are exact; possibly, along any other path. Regrouping children under a new intermediate
  parent changes which elements expose a port, but not the relation of any element around
  the group.

### 3.10 `domain` (packs only)

A domain a pack declares, and what the pack's code implements for it
([ADR 0014](../decisions/0014-packs.md) §4). The data alone says which names a pack takes.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the pack's namespace |
| `capabilities` | set of `set`, `version_scheme`, `type_source`, `binding`, `edges` | yes | At least one (below) |
| `grammars` | set of grammar names | | The Tree-sitter grammars the pack's code reads files with, for this domain: language names of `tree-sitter-language-pack` (`python`, `typescript`, `tsx`), [ADR 0020](../decisions/0020-reading-code.md). Pack code may use only the grammars its domains declare, and `pernocta pack fetch` fetches them |
| `description` | string | | |

| Capability | The pack's code provides |
|---|---|
| `set` | A set algebra over the domain's values (ADR 0008): `domain:value` atoms in types and intervals |
| `version_scheme` | Parsing and ordering versions, so `domain:<range>` becomes an interval (§2.4) |
| `type_source` | Reading `domain:@<path>#<fragment>` from a type-source file ([ADR 0011](../decisions/0011-type-sources.md)) |
| `binding` | Use as a binding scheme in `binds` (§2.5): listing definitions, existence and containment ([ADR 0004](../decisions/0004-bindings.md)) |
| `edges` | Listing each file's imports, from the module or definition that imports to the symbols it names ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §2, pack-api.md §10). Needs `binding` |

One prefix form, `<domain>:`, covers all of them.
- A `version_scheme` domain's values are ranges, whose set algebra the core supplies, so it
  counts as `set` too.
- `type_source` needs `set`: a reference resolves to a value of the domain.
- A capability without a loaded implementation makes the affected values *unknown* (P14),
  never an error (K11). How pack code implements each capability is
  [pack-api.md](pack-api.md).

## 4. Example

The USGS service's `results` port produces data whose documented and observed types
differ, so its type is an external interval over two named types that point into a JSON
Schema type source. Its output depends only on the incoming request and on things outside
the model. It is the image of the template's `results` port:

```toml
[[port]]
id = "P-W4C2CD3J"
element = "E-85SYEMAH"
name = "results"
direction = "produces"
kinds = { exact = ["data"] }
type = { must = "custom.usgs_events_observed", may = "custom.usgs_events_documented", basis = "external" }
templates = [
  { of = "custom:P-9T4FD3RE", instance = "T-5WQX2E9N" },
]
affected_by.data = [
  "P-QK3RZN04",
  "unmodelled",
]
```

```toml
[[type]]
name = "custom.usgs_events_observed"
definition = "json:@pernocta/types/usgs_events.schema.json#/$defs/observed"
```

The decoder imports two classes from pydantic. The connection, not the ports, says exactly
what crosses. It follows no template, since no Python pack provides one yet:

```toml
[[connection]]
id = "C-P1J5S9FP"
from = "P-FV6830FG"
to = "P-7FN4CQSA"
kinds = { exact = ["data"] }
type = { exact = "{python.symbol:pydantic:BaseModel, python.symbol:pydantic:ConfigDict}" }
phase = "load"
```

An invariant: the database never causes the CLI to act.

```toml
[[invariant]]
id = "I-4K7Q9MZ2"
kind = "trigger"
shape = "no_path"
from = [
  "E-X83MCHW3",
]
to = [
  "E-C1T3GKQ2",
]
```

## 5. Canonical form of model files

Every model file pernocta writes satisfies all of these. Together they give each model
exactly one byte representation.

| # | Rule |
|---|---|
| C1 | UTF-8 without a byte-order mark; LF line endings; a final newline; no tabs; no trailing whitespace |
| C2 | The file starts with exactly these two comment lines, then one blank line: `# pernocta model file. Written by pernocta; do not edit by hand (ADR 0010).` and `# Format: docs/spec/record-format.md.` Then the format version, `format = "0.18.0"`, and one blank line before the records, if any (§10). No other comments anywhere |
| C3 | Records appear as `[[<type>]]` blocks, sorted by key (`id` or `name`) in code-point order, separated by exactly one blank line |
| C4 | Inside a record: fields in the order of §3, one per line, as `key = value`; then the dotted tables, each in the order of §3 and sorted by key within it (`affected_by.<kind>`, `attrs.<key>`). Fields equal to their default, and dotted entries with nothing in them, are omitted (§2.2) |
| C5 | Keys are bare (`[A-Za-z0-9_-]+`) where possible, otherwise basic-quoted |
| C6 | A string is a **literal string** (`'…'`) if it contains `"` but no `'` and no control characters. Otherwise it is a **basic string** (`"…"`) with these escapes: `\"` `\\` `\b` `\t` `\n` `\f` `\r`, and `\uXXXX` (upper-case hex) for other characters below U+0020 and U+007F. Everything else is written as UTF-8. Multi-line strings are never used |
| C7 | Integers are decimal, with no sign for non-negatives and no underscores. Floats use the shortest representation that round-trips (Python `repr`). `inf` and `nan` are not allowed. Booleans are `true` / `false` |
| C8 | Arrays: empty arrays are omitted, except where the empty set is not the default: `affected_by.data = []` ("affected by nothing") differs from an absent `affected_by.data` ("affected by every input and `unmodelled`"). Arrays inside inline tables (`kinds = { exact = ["data"] }`) are written on one line. Otherwise each array is multi-line: `key = [`, then each item on its own line indented two spaces and followed by a comma, then `]` on its own line |
| C9 | `set` arrays are sorted by each item's emitted text (code-point order); `list` arrays keep their order |
| C10 | Inline tables (intervals, array items such as `templates` entries, and the values of `attrs.<key>`) are written `{ k = v, k2 = v2 }`, keys in the order defined for that table, one space inside the braces, `, ` between entries |
| C11 | Type expressions and domain values are stored in their canonical text (types.md §2.2). JSON Schemas are written as compact JSON in RFC 8785 (JCS) canonical form |

## 6. Loading and validation

Two outcomes are distinguished:
- An **error** stops the file from loading. pernocta refuses to write the model until it
  is fixed.
- A **finding** is reported by `pernocta check`; the model still loads.

| Condition | Outcome |
|---|---|
| No `format`, or a format version other than this document's (§10), in any file of this format | error: the file is not read further |
| Not UTF-8, invalid TOML, unknown record type or top-level key | error |
| Unknown core field, wrong value kind, malformed ID or wrong prefix, a name that isn't snake_case, `exact` together with `must`/`may`, a `type` record with both `refines` and `definition`, a `templates` entry without an `instance`, a template element with `binds`, an unparseable type expression, an interval bound that isn't a value of its field's kind (§2.3) | error |
| Duplicate ID or registry name (across all shards), or a type stored as both file and shard directory | error |
| A name defined outside its owner's namespace (§2.1); a `domain` record in a project; a file a pack may not hold (§9.1); a malformed `pack.toml` (§9.2) | error |
| A record file directly in `templates/`, rather than in a template's directory; a template directory whose name isn't snake_case | error |
| A template record that refers to a record of another template: a parent, element, port, `affected_by` entry or invariant reference (§3.5) | error |
| An ID used in both the project's model and its templates (§2.1) | error |
| Valid but not canonical (for example after a hand edit or a git merge), including records stored in the wrong shard | finding **S1** (info). The next write rewrites the file canonically |
| A requirement file without front matter, with front matter that isn't YAML, without `id`, `title` or a valid `kind`, with a malformed `parent` or `references`, or with an ID another requirement file has (§7) | error |
| A cycle through `parent` | finding **S2** (error severity), once per group of elements that contain each other |
| Duplicate names among one parent's children (or among top-level elements, or a template's top-level elements), within one element's ports, or among views | finding **S3** (warning) |
| A view's `expanded` entry for an element it doesn't draw, or a `hidden` entry for one it wouldn't draw anyway | finding **S4** (warning) |
| Two primary views of one element, or a primary view of no element | finding **S10** (warning); entering opens the one with the lowest ID |
| A connection whose `from` doesn't produce or whose `to` doesn't consume | finding **S5** (error severity) |
| An element with both children and bindings | finding **S6** (error severity) |
| A port owned by an element that has children: not yet delegated to a child | finding **S7** (info) |
| `affected_by` on a consuming port, a list naming anything but `unmodelled` and consuming ports of the same element (or of elements inside it), or a list for a kind the port can't carry | finding **S8** (warning) |
| `affected_by` on a port owned by an element that has children: a claim no code backs until the port is delegated | finding **S9** (warning) |
| Reference to a missing record, requirement, requirement section (in `satisfies`, structure-format RL3), parent requirement, type-source definition or icon file, to a name that nothing defines, or to an instance that doesn't exist | finding **D7** broken reference (error severity) |
| A requirement's front matter with a key §7.1 doesn't define | finding **RQ1** (warning) |
| A requirement file whose name isn't `<its ID>-<slug>.md` | finding **RQ2** (warning): the ID in the front matter is the one that counts |
| Requirements whose `parent`s form a cycle | finding **RQ3** (error severity) |
| A requirement's generated block that doesn't match the model (§7.2, structure-format RL2) | finding **RL2** (warning); `pernocta format` rewrites it |
| A requirement that no element or invariant satisfies | finding **D6** coverage gap (info) |
| A binding that names nothing: a symbol its language pack resolves to no definition, or a `path` glob that matches no file ([ADR 0020](../decisions/0020-reading-code.md) §5) | finding **D1**, graded by the element's `lifecycle_status` ([ADR 0019](../decisions/0019-lifecycle-status.md) §2): info from `proposed` to `design` and when `decommissioned`, error from `implementation` to `deprecated`, warning when not stated. When the pack can't tell (a file it couldn't read completely), at most a warning. A binding nothing can check is D9 instead |
| A file a language pack's `include` takes, whose top-level definitions some element's bindings don't cover, unless `[unmapped] exclude` names it | finding **D4** unmapped code (info), once per file |
| A binding nothing can check: its domain's pack declares the `binding` capability but has no working implementation of it (K11, K12), or its grammars can't be loaded (K15). A binding to a domain no pack declares is K6 or D7 | finding **D9** (error severity), once per binding |
| Code two elements' bindings tie for, by [ADR 0004](../decisions/0004-bindings.md)'s resolution: a symbol binding beats a path binding, the innermost bound definition wins, then the most specific glob | finding **D8** ambiguous binding (warning), once per group of tied elements |
| A lifted edge ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §4): imports from code one element owns of code another owns, with no connection of kind `requires` (or a kind refining it) between the two or between ancestors of them | finding **D2** undeclared dependency (warning), once per pair of elements, at the first import: info when a connection between them only may be `requires`, or while either element is before `implementation` or `decommissioned` (ADR 0019). Where the edge alone breaks a `no_path` invariant, D10 replaces it |
| A connection that is definitely `requires`, between elements neither of which contains the other, with no lifted edge from the source or its descendants to the target or its descendants, unless it has `attrs.asserted = true` (under whichever kind declares it) | finding **D3** unsupported connection (warning): info while some of the source's files' imports are unknown, or while either element is before `implementation` or `decommissioned`. No finding when nothing the source owns has its imports read, or the target owns no code |
| An invariant over a kind `requires` is or refines, broken on the lifted imports (ADR 0030 §5, amended 2026-11-17): a place is an element and a file; an import is a step from where it is written to where what it names is, and the places of one file reach one another. An element, or an ancestor of it, referenced by the invariant is covered; ports stand for nothing there | finding **D10** forbidden dependency, once per invariant, with the shortest path and its imports, at the first import: error along definite steps; warning when the path enters an element through one file and leaves through another; info while an element on it is before `implementation` or `decommissioned`. G10 stays the finding for the model's graph |
| A requirement's `references` entry, or a relative link in its body, to a file that doesn't exist or lies outside the project, or to a heading a Markdown file doesn't have (§7.4) | finding **D7** broken reference (error severity) |
| A kind's icon that isn't a graphics-only SVG (§9.3), or that leads outside its owner's root | finding **K1** (error severity); the icon isn't used |
| A pack that `[packs]` lists, or that a pack `requires`, but that isn't available | finding **K2** (error severity), once per listing. Everything the pack would provide is *unknown*, so checks that depend on it grade as unknown (P14) |
| A name from a pack its user doesn't declare: the project uses a pack it doesn't list in `[packs]` (one present only as another pack's dependency), or a pack uses one it doesn't `require` | finding **K3**: error severity for the project, warning for a pack (the project can't fix a pack) |
| Kinds that refine each other in a cycle, or types refined or defined through each other | finding **K4** (error severity) |
| A name of the wrong category or sort, such as a kind refining a domain, an element whose `kind` is a type, or a connection's `kinds` naming an element kind | finding **K5** (error severity) |
| A domain used for something it doesn't declare (§3.10): a version value without `version_scheme`, a binding without `binding`, a value in a type without `set`, a type reference without `type_source` | finding **K6** (error severity) |
| An installed pack directory that can't be used, for a pack the project lists or needs: its name doesn't match its manifest, its manifest is invalid, or two builds of one version are installed | finding **K7** (warning). A chosen pack that fails to load is K7 with error severity, and what it provides is *unknown* |
| A pack that is installed, but whose ranges no installed version satisfies | finding **K8** (error severity), naming each range and where it comes from. What the pack provides is *unknown* |
| No `packs.lock`, or one out of date (§9.5) | finding **K9** (warning) |
| A locked version that isn't installed, or whose content differs from the lock (§9.5) | finding **K10** (error severity) |
| A domain capability the pack declares but whose code doesn't implement it, or a pack without code that declares domains | finding **K11** (info): its values are *unknown* |
| Pack code that can't be used: a forbidden import, an unsupported `api`, a failed import or entry function, or a registration its `domains.toml` doesn't declare ([pack-api.md](pack-api.md)) | finding **K12** (error severity). Its capabilities stay *unknown*; a wrong registration is refused on its own |
| A pack listed in `[packs]` whose names nothing in the project uses | finding **K13** (info) |
| A kind that inherits different defaults for one attribute from different ancestors, and declares none itself | finding **K14** (error severity), where the ancestors meet |
| A `[pack.<id>]` table its pack refuses (§8), including an `include` that isn't a list of relative globs | finding **K16** (error severity) |
| A grammar in a domain's `grammars` that pernocta doesn't have, or that isn't fetched ([ADR 0020](../decisions/0020-reading-code.md) §1) | finding **K15**: error severity for a grammar pernocta doesn't have, warning for one not fetched (`pernocta pack fetch`). What the pack reads with it is *unknown* |
| A connection's kinds that don't lie within one of its ports' kinds (§2.3) | finding **G1** |
| A port or connection of a kind a project convention covers (§8), without the kinds it requires | finding **G4** |
| A `templates` entry naming a template record nothing defines, an instance naming a template nothing defines, or either naming a pack not listed in `[packs]` | finding **D7** (error severity). A pack that is listed but unavailable makes the entry *unknown* instead |
| A broken mapping (§3.5): an entry whose `of` isn't part of the template its instance follows; two images of one template record in one instance; an image not in its template's place (a child element outside the image of its template's parent, a port on another element or with another `direction`, a connection between other ports) | finding **M1** (error severity) |
| An instance with no image of some of its template's records | finding **M2** (warning), once per instance, located at the instance record, listing them |
| A template that follows itself, directly or through other templates | finding **M3** (error severity) |
| An image's kinds that don't lie within its template's (§2.3) | finding **G5** |
| An image's type that doesn't lie within its template's | finding **G6** |
| An image's output affected by more than its template's allows | finding **G7**: error for a written list, which is exact; warning for an absent one, which may name more |
| An invariant's copy weaker than its template | finding **G8** (error severity; warning where whether its kind is broader is unknown) |
| An invariant violated, or possibly violated (§3.8) | finding **G10**: error along a path of definite connections and written list entries; otherwise a warning. With the path |
| A connection's type against its ports' types (types.md §4): what the producing port may produce, and what the consuming port accepts. An absent connection type is derived from the producing port's, met with its template connection's if it follows one | finding **G9**: impossible is an error, a known mismatch a warning, a possible mismatch a warning, or info when the doubt is an open decision |
| Inside a template context: any finding above of error severity, located in `templates/` | as above; findings of lower severity are not reported there (§3.5) |
| A name, domain value, type reference or binding from a pack that isn't available, or whose domain isn't implemented | no finding of its own: it is *unknown* (P14), and the pack's K2 or the capability's K11 says why |

G2 and G3, which checked protocols' role and message kinds, are retired with protocols
(ADR 0017); their codes aren't reused.

**Graded findings (G).** Kinds are closed world, closed upwards through the hierarchy
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §2). A problem that holds for every
set of kinds the intervals allow is an error; one that holds for only some is a possible
problem: a warning, or info when the doubt is an open decision (`basis = "open"`), as in
partial-knowledge §5. Absent kinds are `[∅, ⊤]`, so they make problems possible.

A git merge can leave dangling references, duplicate names or duplicate IDs. Duplicate IDs
are resolved by the merge driver (ADR 0003); the rest are findings, so a merged model
always loads and its problems can be shown and fixed.

## 7. Requirement files

People edit requirement files by hand. pernocta only rewrites the generated block (§7.2),
preserving everything else byte for byte.

### 7.1 Name and front matter

- **File name:** `R-XXXXXXXX-<slug>.md`, where the slug is `[a-z0-9-]+` and is for
  readability only. The ID in the front matter is authoritative.
- **Front matter:** YAML 1.2 between a first line `---` and the next `---` line.

| Key | Kind | Req. |
|---|---|---|
| `format` | the format version, `0.18.0` (§10) | yes |
| `id` | `R-` ID | yes |
| `title` | string (natural language) | yes |
| `kind` | `functional`, `quality`, `constraint`, `external` | yes |
| `parent` | `R-` id | |
| `references` | list of strings (repo-relative paths with optional `#anchor`, or URLs) | |

Unknown keys are a finding (warning), not an error. Provenance is not stored here
([ADR 0001](../decisions/0001-source-of-truth.md)). The body is CommonMark. A file
pernocta creates (`pernocta req new`) has its keys in the order above, and an empty
generated block.

### 7.2 Reverse-link block

pernocta keeps this block in sync with the elements whose `satisfies` points at the
requirement (structure-format §10). Forward links are the source of truth.

```markdown
<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-D70BVZM8](../model/elements.toml) event_store (custom.repository), section [Options](#options)
<!-- pernocta:end implemented-by -->
```

- One line per (element, section) pair, sorted by element ID, then by slug.
- The format is: `- [<id>](<relative path to the file or shard holding the record>)
  <name> (<kinds>)`, `<kinds>` being the element's kinds separated by `, ` when they are
  exact, and left out with their parentheses otherwise; followed by
  `, section [<heading text>](#<slug>)` when the reference names a section.
- If no element satisfies the requirement, the block holds no lines.
- If the block is missing, pernocta appends it at the end of the file after one blank
  line. If it is present, pernocta replaces only the lines between the markers.
- A block that doesn't match the model is a finding (RL2), until the next write fixes it.

### 7.3 Heading slugs

A heading's slug is computed as follows (compatible with GitHub's anchors for ordinary
headings):

1. Take the heading's plain text, with inline markup removed.
2. Lower-case it.
3. Remove every character that is not a letter, digit, space, hyphen or underscore
   (Unicode categories L and N count as letters and digits).
4. Replace each space with `-`.
5. If the same slug occurred earlier in the document, append `-1`, `-2`, … in document
   order.

### 7.4 References and links

People and agents edit requirement files by hand; pernocta writes only the generated
block. What a requirement points to drifts as the repository changes, so `check` reports a
stale reference as D7:

- **Front-matter `references`** are relative to the project root (§8, `project.root`).
  **Links and images in the body** are relative to the requirement file, as Markdown
  renders them; a target starting with `/` is relative to the project root, and one that
  is only `#anchor` names a heading of the same file.
- The file must exist inside the project. An `#anchor` into a Markdown file must be one of
  its headings' slugs (§7.3; front matter is skipped). An anchor into any other file isn't
  checked.
- URLs, and anything else with a scheme (`https:`, `mailto:`), aren't checked: checks run
  offline (P7).
- Links inside the generated block are pernocta's, and checked as RL2.

## 8. `pernocta.toml`

People may edit this file. When pernocta writes it, it uses the canonical rules of §5
where they apply, without the model-file header.

| Key | Kind | Meaning |
|---|---|---|
| `format` | string, required | The format version (§10): `"0.18.0"` |
| `[project] name` | name | |
| `[project] root` | path | Project root, relative to `pernocta/`. Default `".."` |
| `[packs]` | table: pack ID → version range | The packs this project uses directly (§9.1). Their dependencies are resolved automatically |
| `[pack.<id>]` | table | Configuration of a listed pack, validated by that pack (K16). One key is the core's: `include`, a list of globs (§2.5), names the files a language pack's binding scheme reads ([ADR 0020](../decisions/0020-reading-code.md)) |
| `[integration.<id>]` | table | Integration configuration (§9) |
| `[conventions.kinds]` | table: connection kind → set of kinds | Whatever has the key kind must also have these: `trigger = ["data"]` makes every trigger also data ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §7) |
| `[unmapped] exclude` | set of globs | Paths never reported as unmapped (D4) |
| `[exports] dir` | path | Export directory, relative to `pernocta/`. Default `"exports"` |
| `[model.shards]` | table: record type → int | Shard key length *k* (§1). Absent or `0` means a single file |

```toml
[packs]
messaging = ">=1.2.0 <2.0.0"
python = "*"

[pack.python]
include = ["src/**/*.py"]
```

`[plugins]` and `[plugin.<id>]`, from before ADR 0014, are refused with an error.

## 9. Packs

A pack is a versioned directory of pre-modelled ideas: kinds, templates, named types and
domains, with icons, type-source files, integration manifests and optional code
([ADR 0014](../decisions/0014-packs.md), [ADR 0017](../decisions/0017-templates.md)).

### 9.1 Layout and loading

```
<user data dir>/pernocta/packs/<id>/<version>/
  pack.toml          # the manifest (§9.2)
  kinds.toml  types.toml  domains.toml
  templates/         # the pack's template context (§3.5): one directory per template
    elements.toml  ports.toml  connections.toml  invariants.toml
  types/…            # type-source files
  icons/*.svg        # §9.3
  integrations/*.toml  # §9.4
  code/…             # only with [code] in pack.toml
```

- **Where:** one user-global directory, `<user data dir>/pernocta/packs/`, where the user
  data directory comes from platformdirs (`$XDG_DATA_HOME`, default `~/.local/share`, on
  Linux). `PERNOCTA_PACKS_DIR` overrides it. Several versions of a pack may be installed
  side by side. There is no project-local pack directory.
- **Which:** the project lists the packs it uses directly in `[packs]` (§8), each with a
  semver range; packs list theirs in `[requires]` (§9.2).
  - **Ranges** are comparators `=`, `>`, `>=`, `<`, `<=` on full `x.y.z` versions,
    space-separated for "and", with `||` for "or". `*` is any version, and a bare version
    means `=`. There is no `^` or `~`, and no partial versions.
  - **Pre-releases** follow npm: a pre-release is admitted only by an "and" group with a
    comparator naming a pre-release of the same `x.y.z`. `>=1.0.0-rc.1 <2.0.0` admits
    `1.0.0-rc.2` and `1.5.0`, but not `1.5.0-beta`.
  - **Resolution** chooses the newest installed versions that satisfy every range,
    transitively, backtracking where it must (resolvelib), so a solvable set is never
    reported as a conflict.
  - **The lock** (§9.5) pins the result, and checks use it.
  - pernocta's own semver (`src/pernocta/semver.py`) is separate from any pack that models
    semver for projects (ADR 0014 §10).
- **Record files** use the record specs, canonical form and errors of a project's model
  files, with the header `# pernocta pack file. Format: docs/spec/record-format.md.` and
  the format version. A non-canonical pack file is reported (S1); pernocta never rewrites pack files.
- **Names** in a pack's files are in the pack's namespace (§2.1).
- **Paths** (`icon`, `@<path>` in type sources) resolve against the pack's directory.
- **A pack may not hold** elements, ports, connections or invariants except as templates in
  `templates/<name>/`, views at all, or any other `.toml` file at its root or in a template's directory. A `code/` directory without `[code]`, or `[code]` without a
  `code/` directory, is an error.

### 9.2 `pack.toml`

Written by the pack's author.

| Key | Kind | Req. | Meaning |
|---|---|---|---|
| `format` | string | yes | The format version (§10): `"0.18.0"` |
| `id` | pack ID | yes | The pack's namespace (§2.1) |
| `version` | semver version | yes | [semver 2.0.0](https://semver.org) |
| `title` | string | yes | |
| `description` | string | | |
| `license` | string | yes | An SPDX license expression |
| `[code] entry` | `<module>:<function>` | with `[code]` | The entry point of the pack's code, in `code/`. Whether a pack has code is derived from this table |
| `[code] api` | semver version | with `[code]` | The version of the pack API the code is written against: `"0.0.0"` ([pack-api.md](pack-api.md)). Another version is K12 |
| `[requires]` | table: pack ID → version range | | Other packs this one uses |

```toml
format = "0.18.0"
id = "testkit"
version = "0.1.0"
title = "Test kit"
description = "A synthetic pack for pernocta's own tests."
license = "MIT"
```

### 9.3 Icons

Icons are SVG, graphics only, checked against an allowlist after parsing with defusedxml,
which refuses DTDs and entity expansion (`src/pernocta/store/svg.py`):
- **elements:** `svg`, `g`, `defs`, `symbol`, `use`, `path`, `rect`, `circle`, `ellipse`,
  `line`, `polyline`, `polygon`, `linearGradient`, `radialGradient`, `stop`, `clipPath`,
  `mask`, `title`, `desc`, all in the SVG namespace
- **attributes:** geometry, presentation, gradient, clipping and masking attributes, `id`,
  `class`, `style`, `role`, `aria-*`, `xml:lang`, `xml:space`
- **references** stay inside the file: `href` (or `xlink:href`) only `#…`, and `url(#…)`
  only
- **refused:** everything else, including `script`, `foreignObject`, `image`, `style`
  elements, SMIL animation, event-handler attributes, `@import`, and attributes from other
  namespaces
- **size:** at most 64 KiB

An icon that fails is finding K1, and isn't used.

### 9.4 Integration manifests

Packs ship one TOML manifest per integration (P5), in `integrations/`. Projects do not
contain manifests, only `[integration.<id>]` configuration.

| Key | Kind | Meaning |
|---|---|---|
| `id` | registry name | |
| `title` | string | |
| `detect` | set of detectors | `file:<glob>`, `command:<name>` (on `PATH`), `env:<VAR>` |
| `requires` | set | `secret:<NAME>`, read from the environment or a keychain, never from the repo |
| `writes` | set of paths | Every file the integration may create or change |
| `config_schema` | path inside the pack | JSON Schema for `[integration.<id>]` |
| `verify` | string | A `pernocta doctor` check name |
| `remove` | table | `delete` (paths) and `revert` (paths restored to their pre-apply content) |

### 9.5 `packs.lock`

The pack versions a project is checked against. It is committed, so the repository, not
the machine, decides what the model means. pernocta writes it, only when asked (`pernocta
pack lock`), by resolving afresh:

```toml
# pernocta pack lock. Written by pernocta; do not edit by hand (ADR 0014).

format = "0.18.0"

[[pack]]
id = "testkit"
version = "0.1.0"
hash = "sha256:…"
```

- One `[[pack]]` per resolved pack, sorted by `id`, dependencies included.
- `hash` is SHA-256 over the lines `<sha256 of the file>  <path>`, sorted by path, as
  `sha256sum` prints them, for every file in the pack except `__pycache__/` and `*.pyc`.

| When loading | Then | Finding |
|---|---|---|
| No lock, and `[packs]` isn't empty | Versions are resolved afresh | K9 (warning) |
| The lock doesn't match `pernocta.toml` and the packs' `requires`: a pack needed but not locked, a locked version outside a range, or a locked pack nothing needs | The lock isn't used; versions are resolved afresh | K9 (warning), with the reasons |
| A locked version isn't installed | The pack is unavailable: what it provides is *unknown* | K10 (error) |
| An installed pack's content differs from its locked hash | The installed pack is used | K10 (error) |
| The lock isn't in canonical form | It is used | S1 (info) |
| The lock can't be read | | error |

## 10. Schemas and versioning

- **JSON Schemas** for every record type and for `pack.toml` are generated from the core's
  record specifications into `docs/spec/schemas/`
  (`uv run python -m pernocta.store.jsonschema docs/spec/schemas`), each `$id` naming the
  format version. They validate *parsed* data, whatever the file syntax. Schemas for the
  front matter, `pernocta.toml` and integration manifests follow when the core reads those
  files.
- **Every file in this format says its version** ([ADR 0035](../decisions/0035-versions.md)):
  `format`, a [semver 2.0.0](https://semver.org) string, now `"0.18.0"`. pernocta reads
  exactly its own version: a file with none, or with any other, older or newer, is not read.
  - **Any change** to what a file may contain or what it means raises the version: a field,
    a record type, a file's name or layout, the canonical form (§5), the core vocabulary, or
    the meaning of a value. New findings don't.
  - **Until compatibility between versions is decided**, every change raises the minor
    version, and the patch stays 0.
  - **No `pernocta migrate` before 1.0.0.** A change that needs files rewritten comes with a
    script in `tools/` (`tools/migrate_0_17.py` added the versions).
  - The pack API (pack-api.md) and the core API (api.md §1) have semver versions of their
    own.
- **Packs version their own kinds and attribute declarations, templates, domains, abstract
  types and symbol syntaxes**, through their semver `version` (§9.2).

## 11. Deferred (not in v1)

These parts of [structure-format.md](structure-format.md) have no v1 syntax yet:
- invariant shapes other than `no_path` and `no_cycle` (`forbids` on single edges,
  `ordered-before`)
- building-block roles, invariants and verification hooks on kinds (from pack code, once a
  declaring record exists for them: [ADR 0014](../decisions/0014-packs.md) §4)
- execution contexts and concurrency attributes
- the remaining structural kinds of connection (`allocated_to`, `owns`, `specializes`,
  `instantiates`, `produces`, `derives_from`, `replaces`). Each becomes a connection kind in
  a pack when it is first needed
- pairing a response with the request it answers
- sequences: the allowed orders of a template's connections (ADR 0017 §8)

v1 covers containment (`parent`, a tree), typed connections with kinds (including dependencies),
templates and their instances, named types, kinds and invariants.

## 12. Open questions

None at present.
