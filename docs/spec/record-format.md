# pernocta file formats, version 1

> **Status: draft v1, revision 4 (2026-10-17).** This is the concrete format that ADRs
> [0001](../decisions/0001-source-of-truth.md), [0002](../decisions/0002-structure-format.md),
> [0003](../decisions/0003-ids.md), [0004](../decisions/0004-bindings.md),
> [0005](../decisions/0005-directory-layout.md),
> [0010](../decisions/0010-tool-written-model-files.md),
> [0013](../decisions/0013-ports-parents-isolation.md) and
> [0014](../decisions/0014-packs.md) decided, revised by the 2026-10-14 review
> ([types.md §0](types.md#0-decisions-review-2026-10-14)). It covers model records,
> bindings, requirement files, project configuration, packs and integration manifests.
>
> Companion documents: [structure-format.md](structure-format.md) (the abstract model),
> [partial-knowledge.md](partial-knowledge.md) (sets and intervals) and
> [types.md](types.md) (type expressions, and what crosses a connection).
>
> A complete example is in [`examples/records/pernocta/`](examples/records/pernocta/): a
> slice of quakelog. pernocta's store loads it with no findings and re-renders every model
> file byte for byte (`tests/test_store_example.py`). The TOML excerpts in §4 are copied
> verbatim from it, and a test checks that they stay so.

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
    elements.toml  ports.toml  connections.toml  views.toml  isolations.toml
    protocols.toml kinds.toml  types.toml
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
| `views.toml` | `view` | `id` (`V-`) |
| `isolations.toml` | `isolation` | `id` (`I-`) |
| `protocols.toml` | `protocol` (project-local definitions) | `name` |
| `kinds.toml` | `kind` (project-local definitions) | `name` |
| `types.toml` | `type` (project-local named types) | `name` |

`domains.toml` (`domain` records, §3.10) exists only in packs.

- **Missing files** mean "no records of that type".
- **Shards.** A record type may instead be stored as several files in a directory named
  after the file: `model/elements/<shard>.toml`. A type must use either the single file or
  the directory, never both.
  - `<shard>` is the first *k* characters after the ID prefix (`elements/4K.toml` for
    k = 2), with *k* set in `pernocta.toml` (§8). Name-keyed types are never sharded.
  - The loader reads every shard. The writer places each record in the shard its key
    determines.
- **Each model file contains records of its one type only**, as a TOML array of tables
  named after the type (`[[element]]`), plus the fixed header comment (§5).

## 2. Common values

### 2.1 IDs, names and references

| Value | Grammar |
|---|---|
| ID | `^[EPCRVI]-[0-9A-HJKMNP-TV-Z]{8}$`. The prefix must match the record type ([ADR 0003](../decisions/0003-ids.md)) |
| Record name (`element`, `port`, `view`) | snake_case: `^[a-z][a-z0-9]*(_[a-z0-9]+)*$` |
| Registry name (protocols, kinds, types, roles, messages, domains) | Dot-separated snake_case segments: `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$`. Protocol names may add `@<version-range>`, with no whitespace (§2.4) |
| Pack ID | One snake_case segment, not reserved (below) |
| Requirement reference | `R-XXXXXXXX` or `R-XXXXXXXX#<slug>`. The slug names a heading in that requirement (§7.3) |

**Registry names put the owner first.**
- The first segment is the pack that defines the name (`python.call`, `python.import`,
  `sql.sqlite`), or `custom` for the project's own (`custom.usgs_fdsn_event`).
- Single-segment names belong to the core or to the pack with that ID:
  - the core vocabulary ([ADR 0013](../decisions/0013-ports-parents-isolation.md) §6): the
    types `any` and `nothing`, the element kind `unit`, the connection kinds `trigger`,
    `data` and `unknown`, and the virtual input `unmodelled`
  - a pack's own ID, such as the protocol `http` from the pack `http`
- **No pack may take a core name, `custom` or `path` as its ID**, so pack names never
  collide with the core's, the project's or the `path` binding scheme.
- **A file defines only names its owner owns** ([ADR 0014](../decisions/0014-packs.md) §3).
  A project's `protocols.toml`, `kinds.toml` and `types.toml` define `custom` or `custom.*`;
  a pack's files define its ID or `<id>.*`. Anything else is an error.
- **Hierarchy is never inferred from a name.** `python.call` is a kind of call because it
  says `refines` with a messaging pack's abstract call protocol, not because of how it's
  spelled.

The cost: all calls can't be listed by name prefix; that takes a registry query. The gain:
names say who owns them, packs can't collide, and protocol names line up with the
domains (`python.type`, `python.symbol`) and bindings (`python:…`) of the same pack.

**Uniqueness:**
- element names are unique among siblings (elements with the same `parent`, or among
  top-level elements)
- port names are unique within their element
- view names are unique

Together these give every element and port a path of names. The CLI and MCP can address
`quakelog.event_store` (an element) and `quakelog.event_store:upsert` (a port), as well as
IDs.

IDs are written in canonical upper case. Readers accept lower case and the Crockford
aliases on input (CLI and MCP arguments), but **files** must hold canonical IDs.

### 2.2 Absent means ⊤

A field that is not written has its default. For every set-valued, interval or type field,
the default is ⊤, "anything" ([ADR 0008](../decisions/0008-declarations-denote-sets.md)).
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
  - type fields (port `type`, connection `carries.*`) hold type expressions
    ([types.md §2](types.md#2-type-expressions))
  - `protocol` fields hold protocol values (§2.4)
  - `role` fields hold role names
  - version fields hold version values (§2.4)
- The writer stores each value's canonical rendering, which is how "`must = may`" is
  decided.

### 2.4 Protocol and version values

- **Protocol values** are registry names with an optional version range:
  `python.call@>=3.12`, `python.import@>=3.12`, `http@1.1`, `custom.usgs_fdsn_event@2`. The
  range uses the protocol's version scheme. The value denotes the set of protocols the
  port or connection can speak.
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
| `kind` | registry name | | Element kind (built in, from a pack, or from `kinds.toml`). Default `unit` |
| `name` | name | yes | Unique among siblings |
| `parent` | `E-` id | | Containing element. Absent means top level. Must not form a cycle |
| `language` | registry name | | Implementation language: a language pack's ID |
| `language_version` | interval of versions | | Versions of `language` the element works with |
| `version` | interval of versions | | The element's own version, typically for externals and libraries |
| `phases` | set of `build`, `load`, `run` | | When the element exists or runs. Absent means all |
| `binds` | set of bindings | | Code the element is bound to (§2.5). **Leaf elements only**: a parent's code is its children's ([ADR 0013](../decisions/0013-ports-parents-isolation.md)) |
| `satisfies` | set of requirement references | | Requirements, or sections of them, this element satisfies |
| `attrs.<key>` | per kind | | Kind-defined attributes, written as dotted keys |

Dependencies are not an element field. They are ports and connections under an import,
link or include protocol (types.md T-1). Glue code that belongs to no child (wiring, a
`main`) is modelled as a child element of its own.

### 3.2 `port`

A port has one job, in one direction (types.md T-4): it either produces or consumes, with
one kind and one type.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `P-` ID | yes | |
| `element` | `E-` id | yes | The element that owns the port: a leaf, or a parent during top-down modelling (§3.9) |
| `name` | name | yes | Unique within its element |
| `direction` | `produces` or `consumes` | yes | |
| `kind` | `trigger`, `data` or `unknown` | | Default `unknown`: some kind, not yet decided |
| `protocol` | interval of protocols | | Default ⊤: the most general port (partial-knowledge PT2) |
| `role` | interval of role names | | The protocol role this port plays. Default ⊤ |
| `type` | interval of types | | What the port can produce or consume. Default ⊤. A pure trigger has type `nothing` |
| `affected_by` | set of `P-` ids and `unmodelled` | | Producing ports only: the inputs (consuming ports of the same element, or for a parent's own port, of the parent or any element inside it) that may affect this output, and `unmodelled` for anything the model doesn't show. **Absent means every input of the element plus `unmodelled`**, which promises nothing |
| `attrs.<key>` | per protocol | | Protocol-defined attributes |

### 3.3 `connection`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `C-` ID | yes | |
| `from` | `P-` id | yes | A producing port |
| `to` | `P-` id | yes | A consuming port |
| `kind` | `trigger`, `data` or `unknown` | | Default `unknown`. Must fit both ports' kinds |
| `protocol` | interval of protocols | | Narrowed by both ports' protocols (an equality constraint, partial-knowledge §4). Default ⊤ |
| `phase` | `build`, `load` or `run` | | When the connection is used. Absent means any |
| `carries.<message>` | interval of types | | What *actually* crosses in that protocol message (types.md §1). Must lie within the message's protocol type. Absent means ⊤, narrowed by derivation |
| `attrs.<key>` | per protocol | | Protocol-defined attributes |

Connections always join two ports, from a producing one to a consuming one. There is no
form that joins elements directly ([ADR 0010](../decisions/0010-tool-written-model-files.md)).
A request and its response are two connections. Linking a response to its request is not
part of v1.

### 3.4 `view`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `V-` ID | yes | |
| `name` | name | yes | Unique among views |
| `elements` | set of `E-` ids | | Elements shown. Their ports, and connections between shown elements, are included |
| `positions` | set of `{ element, x, y }` | | Manual positions (integers) for some shown elements. The others are laid out automatically |

### 3.5 `protocol`

Packs provide most protocols. A project defines its own in `protocols.toml`.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the owner's namespace (§2.1), including `@<version>` |
| `refines` | registry name | | A protocol this one refines, if any. There are no core roots |
| `over` | protocol value | | The protocol this one is carried over |
| `version_scheme` | registry name | | How this protocol's versions are ordered |
| `compatibility` | `exact`, `semver`, `range` | | How versions on the two sides are compared |
| `roles` | set of names | yes | |
| `messages` | list of `{ name, from, to, kind, sync, type }` | yes | `from` and `to` are role names; `kind` is `trigger`, `data` or `unknown`; `sync` (bool) says whether the sender waits for a later message; `type` is the message's type expression, often abstract (`request`, `response`, `error`, from a pack) |
| `sequence` | string | | Allowed message orders (grammar below). Default: any order |

Sequence grammar:

```
seq  = alt
alt  = cat ( "|" cat )*
cat  = rep ( "." rep )*
rep  = atom ( "*" | "+" | "?" )?
atom = message-name | "(" alt ")"
```

### 3.6 `kind`

Packs provide most kinds. A project defines its own in `kinds.toml`.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the owner's namespace (§2.1) |
| `refines` | registry name | yes | The kind it refines (`unit` at the top) |
| `icon` | path | | An SVG file, relative to the owner's root: the pack's directory, or the project root (`pernocta/icons/…`). It must be graphics only (§9.3) |
| `description` | string | | |
| `attrs.<key>` | `{ type, default }` | | An attribute this kind gives meaning to. `type` is a type expression; `default`, if present, is an attribute value (a scalar or an interval) for elements that omit it |

For example:

```toml
[[kind]]
name = "testkit.queue"
refines = "testkit.component"
icon = "icons/queue.svg"
description = "Holds messages until they are taken."
attrs.capacity = { type = "testkit.count", default = 16 }
attrs.ordered = { type = "testkit.flag" }
```

Checking elements' `attrs.*` against these declarations comes with the graded checks.
Roles, invariants and verification hooks are deferred (§11).

### 3.7 `type`

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the owner's namespace (§2.1) |
| `refines` | registry name | | For an abstract type: the named type it refines |
| `definition` | type | | For an alias: the type expression it stands for |

Exactly one of `refines` or `definition` is present.

### 3.8 `isolation`

A constraint that no path exists between two elements or ports in one of the two graphs
([ADR 0013](../decisions/0013-ports-parents-isolation.md) §5). Isolation is never filtered
by type.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `id` | `I-` ID | yes | |
| `from` | `E-` or `P-` id | yes | The source side: an element (with all its descendants) or a port |
| `to` | `E-` or `P-` id | yes | The target side, likewise |
| `kind` | `trigger` or `data` | yes | `trigger`: **from does not cause to**. `data`: **to is independent of from** |
| `satisfies` | set of requirement references | | Requirements this isolation formalises |

### 3.9 Ports of parents (derived)

A port is stored once, with one owning `element`. Which other elements expose it is derived,
never stored:

- **For a connection between ports owned by A and B,** with lowest common ancestor L (or none
  for two separate top-level trees), the port on A is exposed by every ancestor of A
  strictly below L. Likewise for B.
- **A child's unconnected ports are exposed by no parent.**
- **A port a parent owns directly is always exposed by that parent,** even when
  unconnected. It is reported as not yet delegated to a child (S7).
- **A parent's input-to-output relation is composed** from its children's `affected_by`
  lists along their internal connections.
- **A port a parent owns directly takes part in that composition** as follows. As an output,
  its `affected_by` list holds if it has one (finding S9), naming consuming ports of the
  parent or of elements inside it by ID. Without a list, every input of the parent and
  `unmodelled` may affect it. As an input, it may affect every output of the parent that
  the children provide. Delegating the port to a child replaces this with the child's
  list.
- **The relation is an upper bound,** like the lists it is composed from. Regrouping
  children under a new intermediate parent changes which elements expose a port, but not
  the relation of any element around the group.

### 3.10 `domain` (packs only)

A domain a pack declares, and what the pack's code implements for it
([ADR 0014](../decisions/0014-packs.md) §4). The data alone says which names a pack takes.

| Field | Kind | Req. | Meaning |
|---|---|---|---|
| `name` | registry name | yes | In the pack's namespace |
| `capabilities` | set of `set`, `version_scheme`, `type_source`, `binding` | yes | At least one (below) |
| `description` | string | | |

| Capability | The pack's code provides |
|---|---|
| `set` | A set algebra over the domain's values (ADR 0008): `domain:value` atoms in types and intervals |
| `version_scheme` | Parsing and ordering versions, so `domain:<range>` becomes an interval (§2.4) |
| `type_source` | Reading `domain:@<path>#<fragment>` from a type-source file ([ADR 0011](../decisions/0011-type-sources.md)) |
| `binding` | Use as a binding scheme in `binds` (§2.5): listing definitions, existence and containment ([ADR 0004](../decisions/0004-bindings.md)) |

One prefix form, `<domain>:`, covers all four.
- A `version_scheme` domain's values are ranges, whose set algebra the core supplies, so it
  counts as `set` too.
- `type_source` needs `set`: a reference resolves to a value of the domain.
- A capability without a loaded implementation makes the affected values *unknown* (P14),
  never an error (K11). How pack code implements each capability is
  [pack-api.md](pack-api.md).

## 4. Example

The USGS service's `results` port produces data whose documented and observed types differ, so its type is an
external interval over two named types that point into a JSON Schema type source. Its
output depends only on the incoming request and on things outside the model:

```toml
[[port]]
id = "P-W4C2CD3J"
element = "E-85SYEMAH"
name = "results"
direction = "produces"
kind = "data"
protocol = { exact = "custom.usgs_fdsn_event@2" }
role = { exact = "server" }
type = { must = "custom.usgs_events_observed", may = "custom.usgs_events_documented", basis = "external" }
affected_by = [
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
what crosses:

```toml
[[connection]]
id = "C-P1J5S9FP"
from = "P-FV6830FG"
to = "P-7FN4CQSA"
kind = "data"
protocol = { exact = "python.import@>=3.12" }
phase = "load"
carries.provide = { exact = "{python.symbol:pydantic:BaseModel, python.symbol:pydantic:ConfigDict}" }
```

An isolation: the database never causes the CLI to act.

```toml
[[isolation]]
id = "I-4K7Q9MZ2"
from = "E-X83MCHW3"
to = "E-C1T3GKQ2"
kind = "trigger"
```

## 5. Canonical form of model files

Every model file pernocta writes satisfies all of these. Together they give each model
exactly one byte representation.

| # | Rule |
|---|---|
| C1 | UTF-8 without a byte-order mark; LF line endings; a final newline; no tabs; no trailing whitespace |
| C2 | The file starts with exactly these two comment lines, then one blank line: `# pernocta model file. Written by pernocta; do not edit by hand (ADR 0010).` and `# Format: docs/spec/record-format.md, version 1.` No other comments anywhere |
| C3 | Records appear as `[[<type>]]` blocks, sorted by key (`id` or `name`) in code-point order, separated by exactly one blank line |
| C4 | Inside a record: fields in the order of §3, one per line, as `key = value`; then `carries.<message>` lines sorted by message name; then `attrs.<key>` lines sorted by key. Fields equal to their default are omitted (§2.2) |
| C5 | Keys are bare (`[A-Za-z0-9_-]+`) where possible, otherwise basic-quoted |
| C6 | A string is a **literal string** (`'…'`) if it contains `"` but no `'` and no control characters. Otherwise it is a **basic string** (`"…"`) with these escapes: `\"` `\\` `\b` `\t` `\n` `\f` `\r`, and `\uXXXX` (upper-case hex) for other characters below U+0020 and U+007F. Everything else is written as UTF-8. Multi-line strings are never used |
| C7 | Integers are decimal, with no sign for non-negatives and no underscores. Floats use the shortest representation that round-trips (Python `repr`). `inf` and `nan` are not allowed. Booleans are `true` / `false` |
| C8 | Arrays: empty arrays are omitted, except where the empty set is not the default: `affected_by = []` ("affected by nothing") differs from an absent `affected_by` ("affected by every input and `unmodelled`"). Otherwise each array is multi-line: `key = [`, then each item on its own line indented two spaces and followed by a comma, then `]` on its own line |
| C9 | `set` arrays are sorted by each item's emitted text (code-point order); `list` arrays keep their order |
| C10 | Inline tables (intervals and array items) are written `{ k = v, k2 = v2 }`, keys in the order defined for that table, one space inside the braces, `, ` between entries |
| C11 | Type expressions and domain values are stored in their canonical text (types.md §2.2). JSON Schemas are written as compact JSON in RFC 8785 (JCS) canonical form |

## 6. Loading and validation

Two outcomes are distinguished:
- An **error** stops the file from loading. pernocta refuses to write the model until it
  is fixed.
- A **finding** is reported by `pernocta check`; the model still loads.

| Condition | Outcome |
|---|---|
| Not UTF-8, invalid TOML, unknown record type or top-level key | error |
| Unknown core field, wrong value kind, malformed ID or wrong prefix, a name that isn't snake_case, `exact` together with `must`/`may`, a `type` record with both or neither of `refines` and `definition`, an unparseable type expression, an interval bound that isn't a value of its field's kind (§2.3) | error |
| Duplicate ID or registry name (across all shards), or a type stored as both file and shard directory | error |
| Valid but not canonical (for example after a hand edit or a git merge), including records stored in the wrong shard | finding **S1** (info). The next write rewrites the file canonically |
| A name defined outside its owner's namespace (§2.1); a `domain` record in a project; a file a pack may not hold (§9.1); a malformed `pack.toml` (§9.2) | error |
| Reference to a missing record, requirement section, type-source definition or icon file, or to a name that nothing defines | finding **D7** broken reference (error severity) |
| A pack that `[packs]` lists, or that a pack `requires`, but that isn't available | finding **K2** (error severity), once per listing. Everything the pack would provide is *unknown*, so checks that depend on it grade as unknown (P14) |
| A name from a pack its user doesn't declare: the project uses a pack it doesn't list in `[packs]` (one present only as another pack's dependency), or a pack uses one it doesn't `require` | finding **K3**: error severity for the project, warning for a pack (the project can't fix a pack) |
| Kinds or protocols that refine each other in a cycle, or types refined or defined through each other | finding **K4** (error severity) |
| A name of the wrong category, such as a kind refining a domain or an element whose `kind` is a type | finding **K5** (error severity) |
| An installed pack directory that can't be used, for a pack the project lists or needs: its name doesn't match its manifest, its manifest is invalid, or two builds of one version are installed | finding **K7** (warning). A chosen pack that fails to load is K7 with error severity, and what it provides is *unknown* |
| A pack that is installed, but whose ranges no installed version satisfies | finding **K8** (error severity), naming each range and where it comes from. What the pack provides is *unknown* |
| No `packs.lock`, or one out of date (§9.5) | finding **K9** (warning) |
| A domain capability the pack declares but whose code doesn't implement it, or a pack without code that declares domains | finding **K11** (info): its values are *unknown* |
| Pack code that can't be used: a forbidden import, an unsupported `api`, a failed import or entry function, or a registration its `domains.toml` doesn't declare ([pack-api.md](pack-api.md)) | finding **K12** (error severity). Its capabilities stay *unknown*; a wrong registration is refused on its own |
| A locked version that isn't installed, or whose content differs from the lock (§9.5) | finding **K10** (error severity) |
| A domain used for something it doesn't declare (§3.10): a version value without `version_scheme`, a binding without `binding`, a value in a type without `set`, a type reference without `type_source` | finding **K6** (error severity) |
| A cycle through `parent` | finding **S2** (error severity) |
| Duplicate names among sibling elements, within one element's ports, or among views | finding **S3** (warning) |
| A `positions` entry for an element not in the view | finding **S4** (warning) |
| A `carries` key that isn't a message of the connection's protocol | finding (warning) |
| A connection whose `from` doesn't produce or whose `to` doesn't consume | finding **S5** (error severity) |
| An element with both children and bindings | finding **S6** (error severity) |
| A port owned by an element that has children: not yet delegated to a child | finding **S7** (info) |
| `affected_by` on a consuming port, or naming anything but `unmodelled` and consuming ports of the same element (or of elements inside it) | finding **S8** (warning) |
| `affected_by` on a port owned by an element that has children: a claim no code backs until the port is delegated | finding **S9** (warning) |
| A kind's icon that isn't a graphics-only SVG (§9.3), or that leads outside its owner's root | finding **K1** (error severity); the icon isn't used |
| An `attrs.*` key, domain value, type reference or binding whose pack isn't installed, or doesn't implement it | finding (info): unvalidated, treated as *unknown* (P14), never as an error |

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
| `id` | `R-` ID | yes |
| `title` | string (natural language) | yes |
| `kind` | `functional`, `quality`, `constraint`, `external` | yes |
| `parent` | `R-` id | |
| `references` | list of strings (repo-relative paths with optional `#anchor`, or URLs) | |

Unknown keys are a finding (warning), not an error. Provenance is not stored here
([ADR 0001](../decisions/0001-source-of-truth.md)). The body is CommonMark.

### 7.2 Reverse-link block

pernocta keeps this block in sync with the elements whose `satisfies` points at the
requirement (structure-format §10). Forward links are the source of truth.

```markdown
<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-D70BVZM8](../model/elements.toml) event_store (repository), section [Options](#options)
<!-- pernocta:end implemented-by -->
```

- One line per (element, section) pair, sorted by element ID, then by slug.
- The format is: `- [<id>](<relative path to the file or shard holding the record>)
  <name> (<kind>)`, followed by `, section [<heading text>](#<slug>)` when the reference
  names a section.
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

## 8. `pernocta.toml`

People may edit this file. When pernocta writes it, it uses the canonical rules of §5
where they apply, without the model-file header.

| Key | Kind | Meaning |
|---|---|---|
| `format` | int, required | Format version. This document is `1` |
| `[project] name` | name | |
| `[project] root` | path | Project root, relative to `pernocta/`. Default `".."` |
| `[packs]` | table: pack ID → version range | The packs this project uses directly (§9.1). Their dependencies are resolved automatically |
| `[pack.<id>]` | table | Configuration of a listed pack, validated by that pack |
| `[integration.<id>]` | table | Integration configuration (§9) |
| `[unmapped] exclude` | set of globs | Paths never reported as unmapped |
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

A pack is a versioned directory of pre-modelled ideas: kinds, protocols, named types and
domains, with icons, type-source files, integration manifests and optional code
([ADR 0014](../decisions/0014-packs.md)).

### 9.1 Layout and loading

```
<user data dir>/pernocta/packs/<id>/<version>/
  pack.toml          # the manifest (§9.2)
  kinds.toml  protocols.toml  types.toml  domains.toml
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
  files, with the header `# pernocta pack file. Format: docs/spec/record-format.md, version
  1.` A non-canonical pack file is reported (S1); pernocta never rewrites pack files.
- **Names** in a pack's files are in the pack's namespace (§2.1).
- **Paths** (`icon`, `@<path>` in type sources) resolve against the pack's directory.
- **A pack may not hold** elements, ports, connections, views or isolations, or any other
  `.toml` file at its root. A `code/` directory without `[code]`, or `[code]` without a
  `code/` directory, is an error.

### 9.2 `pack.toml`

Written by the pack's author.

| Key | Kind | Req. | Meaning |
|---|---|---|---|
| `format` | int | yes | The pack format version: `1` |
| `id` | pack ID | yes | The pack's namespace (§2.1) |
| `version` | semver version | yes | [semver 2.0.0](https://semver.org) |
| `title` | string | yes | |
| `description` | string | | |
| `license` | string | yes | An SPDX license expression |
| `[code] entry` | `<module>:<function>` | with `[code]` | The entry point of the pack's code, in `code/`. Whether a pack has code is derived from this table |
| `[code] api` | int | with `[code]` | The version of the pack API the code is written against: `1` ([pack-api.md](pack-api.md)) |
| `[requires]` | table: pack ID → version range | | Other packs this one uses |

```toml
format = 1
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

format = 1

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
  record specifications into `docs/spec/schemas/v1/`
  (`uv run python -m pernocta.store.jsonschema docs/spec/schemas/v1`). They validate
  *parsed* data, whatever the file syntax. Schemas for the front matter, `pernocta.toml` and
  integration manifests follow when the core reads those files.
- **`format` changes with any change to core fields.** Unknown core fields are errors, so
  even an added optional field is incompatible with older readers.
  - pernocta refuses to load a newer format.
  - `pernocta migrate` upgrades older formats, writing canonical files.
- **Packs version their own kinds and attribute declarations, protocols, domains, abstract
  types and symbol syntaxes**, through their semver `version` (§9.2).

## 11. Deferred (not in v1)

These parts of [structure-format.md](structure-format.md) have no v1 syntax yet:
- constraint relations other than isolation (`only-via`, `ordered-before`)
- three-or-more-role connectors and `plays-role`
- building-block roles, invariants and verification hooks on kinds (from pack code, once a
  declaring record exists for them: [ADR 0014](../decisions/0014-packs.md) §4)
- execution contexts and concurrency attributes
- lifecycle statuses and `notes` (D-2, D-5)
- the remaining structural relations (`allocated_to`, `owns`, `specializes`,
  `instantiates`, `produces`, `derives_from`, `replaces`). They are connection types, and
  each gets its protocol when it is first needed

v1 covers containment (`parent`), typed protocol connections (including dependencies) and
named types.

## 12. Open questions

None at present.
