# ADR 0013: Connection kinds, one-way ports, parents as wrappers, and isolation

**Status:** accepted (2026-10-16, project owner). Amended the same day: parents' own ports
may list `affected_by` (see [Amendment](#amendment-2026-10-16-lists-on-parents-own-ports)).
Partly superseded by [ADR 0015](0015-kinds-graphs-invariants.md): kinds are sets and form graphs, `affected_by` has a list per
kind, and isolation becomes one shape of invariant (§1, §3, §5 and part of §6). Amended by
[ADR 0017](0017-templates.md): elements may have several parents, and a port is exposed by every element
that contains its owner but not the other end of its connection (§4). Amended by
[ADR 0018](0018-affected-by-lists-are-exact.md): a written `affected_by` list is exact, not an upper bound (§3), except in
templates.
Amended by [ADR 0026](0026-tree-model-and-instance-records.md): containment is a tree again, and §4's exposure rule holds as written; ADR 0017's amendment of it is superseded.
**Supersedes:** [ADR 0012](0012-core-connection-kinds.md).
**Amends:**
- [ADR 0003](0003-ids.md): adds the prefix `I-` for isolation records
- [ADR 0004](0004-bindings.md): only leaf elements bind to code
- [ADR 0009](0009-core-is-format-agnostic.md): the core defines the vocabulary in §5

## Context

ADR 0012 introduced three connection kinds as effects in the type system, isolation as
their graph-wide constraints, and one-way ports. Working through joins (a port waiting
for several inputs) showed that pushing more structure into types made the notation
complex without making models clearer. This ADR keeps the type system for payloads only,
moves the remaining structure into plain fields, and defines how elements relate inputs to
outputs and how parents relate to their children.

## Decision

### 1. Connection kinds are a field, not a type

Ports, connections and protocol messages have a `kind`:

| Kind | Meaning |
|---|---|
| `trigger` | Causality: the producer causes the consumer to act |
| `data` | Influence without causation: a value the producer holds affects the consumer |
| `unknown` | Some kind, not yet decided. It includes any kind added later, and is the default |

- **Both `trigger` and `data` carry typed payloads.** A pure trigger has the type `nothing`.
  A data connection of type `nothing` carries nothing, which is pointless but legal.
- **Templating and inheritance (`abstracts` in ADR 0012) are dropped.** Containment
  (`parent`) covers what was needed, and a separate relation may never be needed.
- **A connection's kind must fit both of its ports' kinds.** `unknown` fits anything as a
  possibility (P14).

### 2. Ports are one-way and single-typed

- **A port either produces or consumes.** A bidirectional exchange uses two ports on each
  side.
- **A port has one type**, an interval of payload types, for its single purpose.
- **There are no joins.** Waiting for several inputs is described by condition lists (§3)
  or, later, by gate elements from a plugin.

### 3. Elements say which inputs affect which outputs

- **Each producing port of a leaf element may list the inputs that can affect it,** in
  `affected_by`: consuming ports of the same element, and the virtual input `unmodelled`.
  `unmodelled` stands for everything the model doesn't show: time, randomness, the
  environment, libraries not modelled.
- **An absent list means "every input of the element, plus `unmodelled`".** That default
  promises nothing: the output can never be shown constant or isolated. Every list someone
  writes narrows it, and can be checked against code later.
- **Lists are upper bounds** ("may affect").
- **Useful guarantees follow from them:**
  - an output not affected by `unmodelled` is a deterministic function of its listed
    inputs, and so can be cached
  - an output affected by nothing is constant
- This is the transfer declaration that partial-knowledge PR3 anticipated. SPARK Ada's
  `Depends` contracts and AADL's flow specifications are the same idea.

### 4. Parents wrap their children

- **Ports are stored once, owned by one element.** A port's owner is usually a leaf.
- **Exposure is derived, never stored.** For a connection between ports owned by A and B,
  with lowest common ancestor L, the port on A is exposed by every ancestor of A strictly
  below L, and likewise for B. So a parent shows exactly the connections that leave it, and
  none of its children's internal ones.
- **A child's unconnected ports are not exposed.**
- **A parent may own ports directly**, which supports top-down modelling. Such a port is
  exposed even when unconnected. A parent-owned port is a finding (info): it hasn't been
  delegated to a child, so no code can implement it. Delegating it changes only the port's
  `element` field; connections keep the same port ID.
- **Parents have no bindings and no `affected_by` lists.** A parent's input-to-output
  relation is derived by composing its children's lists along their internal connections.
  (Amended below: a parent's *own* ports may have lists.)
- **Parents may still satisfy requirements**, and isolation constraints may be stated on
  them and their ports.

### 5. Isolation

| Kind | Isolation | Path rule |
|---|---|---|
| `trigger` | **A does not cause B** | No path from A to B along trigger connections, passing through an element only from a trigger input to a trigger output it lists |
| `data` | **B is independent of A** | No path from A to B along any connection, passing through elements only along their `affected_by` lists |

- **Data isolation includes trigger connections**, because that something happened is
  itself information.
- **`unknown` connections and absent lists are possible edges.** Since lists are upper
  bounds, a check either shows that isolation **holds**, or finds a **possible violation**.
  Known violations need definite information, for example extracted from code later.
- **Isolation is top-level and never filtered by type.** A path without `json:object` can
  still carry the same information in another form.
- **Isolation is a record type** (`isolations.toml`, prefix `I-`) between two elements or
  ports. It may `satisfy` requirements, which is how a requirement like mtbf's R-E1FS
  becomes checkable.
- **It is implemented in slice 1**, in step 4 (graded checks).

### 6. Minimal core vocabulary

The core defines:
- the types `any` and `nothing`
- the kinds `trigger`, `data` and `unknown`
- the element kind `unit`
- the virtual input `unmodelled`

Everything else comes from topic plugins, each organised around one idea (messaging,
build and development dependencies, architectural patterns, concurrency, …). There is no
catch-all standard plugin.

## Consequences

- record-format revision 3:
  - ports: `direction`, `kind`, `type` and `affected_by`
  - connections and protocol messages: `kind`
  - the `isolation` record
  - protocol `refines` becomes optional, since there are no core roots
- New findings: a connection whose ends point the wrong way; a parent with bindings; an
  undelegated parent port; a malformed `affected_by`.
- The example project's top-level `quakelog` element loses its binding; its children carry
  the code.
- Glue code that belongs to no child (wiring, `main`) is modelled as a child element of its
  own, or reported as unmapped.

## Amendment (2026-10-16): lists on parents' own ports

**Context.** In top-down development a parent exists first, abstractly, and is filled in
child by child. In between it is partly delegated: some of its ports belong to children,
others are still its own. Forbidding lists on its own ports would leave those outputs at
the default (affected by everything), which throws away what the developer already knows.

**Decision.**
- **A producing port owned by a parent may have an `affected_by` list.** Its entries are
  consuming ports of the parent or of any element inside it, by ID, plus `unmodelled`.
  For a leaf this is the original rule: consuming ports of the same element.
- **Such a list is a warning finding**: it is a claim no code backs yet. It stays until the
  port is delegated to a child. Delegating changes the port's `element`, so entries that
  then lie outside the child show up as malformed.
- **Composition uses the list** in place of the default. An input owned by a parent, which
  hasn't been delegated, may still affect every output of the parent that its children
  provide.
- Parents still have no bindings, and the relation of a child-provided output is still
  composed from the children.
