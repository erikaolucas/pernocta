# ADR 0015: Kinds form one restricted type system; connection kinds are graphs; invariants are path properties

**Status:** accepted (2026-10-21, project owner). Amended by
[ADR 0016](0016-connections-describe-themselves.md): `role_kinds.<role>` is written
`role.<r> = { kinds = [...] }`, and protocol messages are `message.<m>` tables. Amended by
[ADR 0017](0017-templates.md): protocols are no longer a sort (§1), elements' kinds are
intervals too (§2), and role and message kind requirements become template kinds (§7). Amended by
[ADR 0018](0018-affected-by-lists-are-exact.md): written `affected_by` lists are exact and absent ones unknown (§5), so a
path through elements can definitely violate an invariant (§6).
**Supersedes, in [ADR 0013](0013-ports-parents-isolation.md):**
- §1, a single `kind` per port, connection and message, with `unknown` as a value
- §3, one `affected_by` list per output
- §5, isolation as two fixed kinds of record
- §6, in part: the core vocabulary's connection kinds and `unknown`

**Amends:**
- [ADR 0003](0003-ids.md): the prefix `I-` names an *invariant*, of which isolation is one
  shape
- [ADR 0009](0009-core-is-format-agnostic.md) and [ADR 0014](0014-packs.md): connection
  kinds join the vocabulary packs provide

## Context

ADR 0013 gave ports, connections and protocol messages one kind each: `trigger`, `data` or
`unknown`. Each kind is in effect a graph, and isolation was defined over two of them.
Modelling waiting (a caller blocked until its reply arrives) exposed three limits:
- **A waiting element "runs on its own once unblocked".** That is blocking and triggering
  on the *same* connection, which one kind per connection can't say.
- **Every new behaviour would need a new kind in the core,** and features of its own:
  waiting would need a `waits_for` relation, deadlock detection, and its own isolation.
- **The core decided that a trigger always carries information** (ADR 0013 §5: data
  isolation includes trigger connections). Whether that holds is a modelling convention,
  not a fact about every system.

Generalising connection kinds raised a second question: refinement of kinds looked like a
type system parallel to the one for payloads. It already was one, implemented three
times: the type engine walks named types' `refines`, the registry walks element kinds'
`refines`, and `FinitePoset` is a domain of names ordered by `refines`. Kinds don't need
the full type language, though. A payload type is open world (`request & response` may or
may not be empty), while what a thing *is* must be closed world ("these kinds and no
others"), or an isolation could never be proven. And a single parent per kind is too few:
a protocol should be able to require that elements in a role fall into several kinds at
once.

## Decision

### 1. Sorts: named hierarchies, one implementation

A **sort** is a hierarchy of names declared by records:

| Sort | Declared by | Used by |
|---|---|---|
| payload types (abstract) | `type` records | payload type expressions: the full language ([types.md](../spec/types.md)) |
| element kinds | `kind` records with `applies_to` including `element` | element `kind` |
| connection kinds | `kind` records with `applies_to` including `connection` | `kinds` on ports, connections and protocol messages (§3) |
| protocols | `protocol` records | protocol values |

`kind` and `type` stay separate record types: kinds of things and types of payload read as
different files, and only types may be aliases (`definition`). Everything else about a
hierarchy is written once:

- **`refines` is a set,** for kinds and types alike. A hierarchy is a directed acyclic
  graph, not a tree. A thing of kind *x* is also every kind *x* refines, transitively.
- **`includes`** is the same relation written from the parent's side: `custom.runnable`
  with `includes = ["c4.component", "c4.container"]` makes both of them `custom.runnable`.
  It lets a project or pack name a union of kinds it doesn't own, without editing their
  packs. Its effect holds only in the registry that loads it.
- **One `Hierarchy` in the core** (`sets/`) answers "is *x* a *y*?" three-valued: it follows
  `refines` and `includes`, answers *unknown* for names whose pack isn't available, and
  stops at cycles. The type engine, the registry and every kind check use it, replacing
  today's three walks.
- **One set of registry checks for every sort:** unknown names (D7), cycles (K4), a name of
  the wrong sort or category (K5, which also covers an element kind including a connection
  kind), and names used from undeclared packs (K3).
- **A new sort needs no new machinery:** records with `refines`, and fields that name it.
  Roles, phases, requirement categories and trust zones are likely candidates.

### 2. Kinds are a restricted type system

What a thing is, is a **set of names of one sort**, closed upwards under the hierarchy: an
element of kind `c4.component` is also every kind `c4.component` refines or that includes
it.

- **Values are intervals of such sets** (record-format §2.3), as for every set-valued field
  (P14): `{ exact = ["data", "trigger"] }`, or `{ must = ["data"], may = ["data",
  "trigger"] }` for "data, and perhaps a trigger". Absent means `[∅, ⊤]`: no kind is known,
  and any is possible, including kinds defined later.
- **Requirements are sets of names meaning "all of these".** "Any of these" is expressed by
  naming the union with `includes`.
- **Nothing else.** No negation, unions, collections or domain values: those are what make
  payload types open world. Every question is whether a name lies in the upward closure of
  a finite set, decided in linear time.
- **Checks are three-valued:**
  - a required kind present in the closure of `must` is satisfied
  - one absent even from the closure of `may` is violated
  - otherwise it is possibly violated
  - names whose pack isn't available make the answer unknown
- **The core supplies one generic domain for it**, with intervals, grading and the lattice
  laws of the existing `sets` machinery, so `pernocta.packapi.testing` checks it like any
  other domain.

### 3. A connection's kinds are a set, and each kind is a graph

- **Ports, connections and protocol messages have `kinds`**, a value as in §2 over the
  connection-kind sort. This replaces `kind` and the value `unknown`.
- **Each connection kind is a graph.** A connection is a definite edge of kind *k*'s graph
  when *k* is in the closure of its `must` set, and a possible edge when *k* is in the
  closure of its `may` set. So `concurrency.interrupt`, refining `concurrency.wait` and
  `trigger`, puts its connections in both graphs.
- **Kinds on one connection are related; kinds on different connections are not.** A
  connection whose kinds are `data`, `trigger` and `concurrency.wait` is a reply that
  delivers a value, resumes the caller, and is what the caller blocks on: one event, in
  three graphs. The same kinds on three connections would be three separate facts. Kinds
  on one connection share its protocol and carried type; kinds that need different
  payloads belong on different connections.
- **A connection's kinds must lie within each of its ports' kinds**, and include the kinds
  of every protocol message it carries. Both are graded checks.

### 4. The connection-kind vocabulary is open

- **The core defines two connection kinds:** `trigger` (the producer causes the consumer
  to act) and `data` (a value the producer holds affects the consumer). Neither refines
  the other.
- **Packs and projects define more** as `kind` records with owner-first names
  (`concurrency.wait`). `applies_to` (a set of `element` and `connection`) says which sorts
  a kind belongs to. Element kinds keep `unit` as their implicit top; connection kinds
  have none.
- **A new kind needs no change to the core.** Every kind's graph is built, traversed and
  constrained by the same rules (§5, §6).

### 5. `affected_by` has one list per connection kind

```toml
affected_by.trigger = ["P-…"]
affected_by.data = ["P-…", "unmodelled"]
affected_by."concurrency.wait" = ["P-…"]   # a dotted kind name is quoted (rule C5)
```

- **A path of kind *k* passes through an element** from an input to an output whose list
  for *k*, or for a kind that refines *k*, names that input, entering and leaving along
  edges of kind *k*.
- **For each kind, an absent list means every input of the element, plus `unmodelled`**,
  and an empty list means none. A list for a kind the output's port can't carry is a
  warning (S8).
- **Parents' relations are composed per kind**, as ADR 0013 §4 composes one relation today.
- **Waiting needs no relation of its own.** "This output can't happen until that input
  arrives" is how a wait passes through an element: `affected_by."concurrency.wait"` is
  the `waits_for` relation proposed while reviewing ADR 0013.

### 6. Invariants: properties of paths in a kind's graph

Isolation and acyclicity are the same thing: a statement about which paths may exist in
one kind's graph. The record that held isolation becomes an **invariant** (prefix `I-`):

| Field | Meaning |
|---|---|
| `kind` | The graph: a connection kind, with every kind that refines it |
| `shape` | `no_path` or `no_cycle` |
| `from`, `to` | For `no_path`: sets of elements (with their descendants) and ports. No path may lead from one in `from` to one in `to` |
| `within` | For `no_cycle`: the elements and ports among which no path may return to where it started |
| `unless_through` | Optional: paths through these elements or ports are allowed |
| `satisfies` | Requirements the invariant formalises |

- **The shapes so far:**
  - `no_path` is isolation: over `trigger` "A does not cause B", over `data` "B is
    independent of A", over `concurrency.wait` "A never waits on B".
  - `no_path` with `unless_through` is structure-format's `only-via`. R-E1FS's "authoring
    reaches the runtime only through the vault" becomes checkable.
  - `no_cycle` over `concurrency.wait` is deadlock freedom; over `trigger`, it rules out
    feedback loops of causes.
- **Checks are three-valued** (P14). Possible edges and absent `affected_by` lists make
  paths possible, so an invariant either **holds**, is **possibly violated**, or, with
  definite edges and lists, is **violated**.
- **Invariants are never filtered by type**, as ADR 0013 §5 decided.
- **New shapes** (an edge-level `forbids`, `ordered-before`) are added as further values of
  `shape` when needed.

### 7. Kind requirements

A kind requirement says that some things must have all of a set of kinds. It is checked as
§2 describes. It appears in three places:

- **Protocol roles:** elements whose ports take part in a protocol in a role must have the
  role's kinds:

  ```toml
  [[protocol]]
  name = "sql.sqlite@3"
  roles = ["client", "server"]
  role_kinds.server = ["c4.container", "sql.database"]
  ```

- **Protocol messages:** a connection carrying a message must have the message's `kinds`
  (§3).
- **Project conventions**, in `pernocta.toml`. Whether a trigger also carries information
  depends on the system and the modeller, so the core doesn't decide it, but a project may:

  ```toml
  [conventions.kinds]
  trigger = ["data"]   # whatever has kind trigger must also have kind data
  ```

  This applies to ports, connections and messages. With it, a project gets ADR 0013's
  rule that data isolation sees triggers.

### 8. Attribute declarations under several parents

A kind inherits the `attrs.*` declarations of every kind it refines or that includes it.
- **The same attribute from several ancestors** must satisfy all of them: its type is the
  intersection (`&`) of their types.
- **Conflicting defaults** from different ancestors are an error, unless the kind declares
  its own default.
- **An icon** is inherited only when exactly one ancestor path provides one.

## Consequences

- **record-format revision 5:**
  - `kinds` replaces `kind` on ports, connections and protocol messages
  - `affected_by.<kind>` dotted lists replace `affected_by`
  - `refines` becomes a set on `kind` and `type` records, and optional for connection
    kinds
  - the `kind` record gains `applies_to` and `includes`
  - the `protocol` record gains `role_kinds.<role>`
  - `invariant` (`invariants.toml`, `I-`) replaces `isolation`
  - `[conventions.kinds]` joins `pernocta.toml`
- **The core vocabulary** keeps `trigger` and `data` as connection kinds. `unknown` is no
  longer a value.
- **One `Hierarchy`** replaces `TypeEngine._ancestors`, `Registry.is_kind` and the walk
  inside `FinitePoset`, and a generic restricted domain implements §2.
- **The example project and the spec snippets are rewritten.** `kind = "trigger"` becomes
  `kinds = { exact = ["trigger"] }`; ADR 0010's "no shorthand" accepts the length.
- **Slice 1 step 4 begins with this change:**
  - records, codecs and specs
  - the integrity findings S5–S9 per kind
  - the derived relation (`Model.affects`) per kind
  - the registry checks per sort
  - kind requirements and conventions
- **Step 4 then checks invariants** over kind graphs, both shapes, instead of the two fixed
  isolations.
- **structure-format §4's graphs** (G_data, G_init, G_wait) and §7.3's constraint relations
  are restated as kind graphs and invariants.
- **Deadlock freedom, "never waits" and `only-via` become expressible** with no
  wait-specific code: a `concurrency` pack declares `concurrency.wait`, and the rest is
  generic.
