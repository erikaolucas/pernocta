# Glossary

The terms pernocta's documents, code and conversations use, with one meaning each, and
every code they cite. An entry summarises; the spec or ADR it cites is normative. Where the
two differ, the spec holds and this file is corrected.

This file is the project's one glossary: FOUNDING §7 points here
([ADR 0036](decisions/0036-vocabulary.md)).

- **Keeping it.** A change that adds a term or a code adds it here; one that changes a
  meaning changes its entry. `tests/kernel/test_finding_codes.py` checks that §3.2 lists
  exactly the findings the core reports.
- **Standard names.** Where a term has an established name in mathematics or software
  engineering, its entry gives it (*Standard:*), with a source, for reading the
  literature. pernocta's documents keep pernocta's term.
- **Citing a code.** A bare code is a finding: `D10`, `K3`. A rule is cited by its own
  prefix where no finding shares it (`P14`, `PK3`, `SF3`, `PR1`, `PT4`), and otherwise
  with its document: `types T-11`, `record-format C5`, `structure-format RL2`,
  `ADR 0034 rule 1`. Wherever a code is cited, say what it means: "D10, a forbidden
  dependency".
- **New codes.** A new code takes the next free number of its prefix (§3), and no code is
  ever given a second meaning. Retired, renamed and planned codes are listed in §3.7.

## 1. Notation

| Notation | Meaning |
|---|---|
| ⊤, ⊥ | The top and bottom of a domain: everything, and nothing. An absent field is ⊤ |
| `[must, may]` | An interval, with `must ⊆ may` (§2.4) |
| `a ⊑ b` | `a` lies within `b` (intervals), or is a subtype of `b` (types) |
| ↑X | The upward closure of a set of kinds: X and every kind its members are |
| `a ≤ b`, for elements | `b` is `a` or an ancestor of `a` |
| yes, no, unknown | The answers of a three-valued question |

## 2. Terms

### 2.1 The three layers and their links

- **Requirements, structure, code.** pernocta's three layers (FOUNDING §2). Requirements
  are Markdown statements of intent; structure is pernocta's TOML records; code is the
  source files and their symbols. Each layer is the source of truth for one thing (P1).
- **Link.** A typed reference between layers: `satisfies` (structure → requirement) and
  bindings (structure → code) exist; `verifies` (test → requirement or element,
  [ADR 0032](decisions/0032-tests-verify.md)) doesn't yet; `references` (requirement →
  external document). FOUNDING §2's `connects` is a connection (§2.3).
  *Standard:* trace link (requirements engineering).
- **satisfies.** On elements and invariants: the requirements, or sections of them, the
  record satisfies or formalises. It is the source of truth; a requirement's reverse-link
  block is derived from it (structure-format RL1). *Standard:* SysML's «satisfy».

### 2.2 Records and files

- **Record.** One TOML table of one record type in pernocta's format: in a model,
  `element`, `port`, `connection`, `invariant`, `view` and `instance`; in a registry,
  `kind`, `type` and, in packs only, `domain` ([record-format §3](spec/record-format.md#3-record-types)).
- **Model.** The project's records under `pernocta/model/`: its intended structure.
  *Note:* in logic a model is a structure that satisfies a theory; in that sense the
  systems a pernocta model admits are its models (*legitimate*, §2.4).
- **Template context.** Where templates live, apart from the model: `pernocta/templates/`
  (owner `custom`) and a pack's `templates/` (owner: the pack's ID).
- **Canonical form.** The one byte representation of a set of records, which pernocta
  writes ([record-format §5](spec/record-format.md#5-canonical-form-of-model-files),
  rules C1–C11; finding S1). Model files are written by pernocta; there is no shorthand
  ([ADR 0010](decisions/0010-tool-written-model-files.md)).
- **ID.** A record's identity: a prefix (§3.5) and eight Crockford base32 characters, as
  `E-85SYEMAH` ([ADR 0003](decisions/0003-ids.md)).
- **Name, path.** A record's snake_case name, unique among its siblings. Names give each
  element a path from the top (`quakelog.event_store`) and each port the path of its
  element (`quakelog.event_store:upsert`).
- **Registry name, owner.** The name of a kind, type or domain. Its first segment is its
  owner: a pack's ID, or `custom` for the project's; single segments are the core
  vocabulary (`trigger`, `unit`, `any`). Hierarchy is never read from a name.

### 2.3 Structure

- **Element.** A thing in the system: a component, store, process, person or external
  service ([record-format §3.1](spec/record-format.md#31-element)). It denotes a set of
  possible things (P14). Every element is a **unit**, the core element kind.
  *Standard:* element (C4, UML); box (wiring diagrams).
- **Containment: parent, child, leaf.** Each element has at most one `parent`, so
  containment is a tree ([ADR 0026](decisions/0026-tree-model-and-instance-records.md));
  one without a parent is **top level**. A leaf has no children. Only leaves bind to code:
  a parent's code is its children's ([ADR 0013](decisions/0013-ports-parents-isolation.md),
  finding S6). **Ancestors** and **descendants** are taken transitively. *Standard:*
  decomposition; the part-of hierarchy.
- **External.** An element standing for something outside the system,
  `attrs.external = true`. Measures leave externals out.
  *Standard:* actor (UML); external system and person (C4).
- **lifecycle_status.** An element's stage: `proposed`, `planning`,
  `requirements_analysis`, `design`, `implementation`, `testing`, `deployment`,
  `maintenance`, `deprecated` or `decommissioned`
  ([ADR 0019](decisions/0019-lifecycle-status.md)). An element before `implementation`,
  or `decommissioned`, is **early**: findings about its code are info.
- **Planned, bound, orphaned, unmapped.** A planned element has no binding yet, and a
  bound one has one. An orphaned element is bound but connected to nothing. Unmapped code
  belongs to no element. All of them are valid states (P9).
- **Port.** A named endpoint of an element, one-way and single-typed: it **produces** (an
  output) or **consumes** (an input), with an interval of connection kinds and one type
  ([record-format §3.2](spec/record-format.md#32-port), types T-4).
  *Standard:* port (UML, SysML, wiring diagrams).
- **Exposes, delegates.** A port is stored once, on its owning element; which ancestors
  expose it is derived ([record-format §3.9](spec/record-format.md#39-ports-of-parents-derived)):
  those strictly below the lowest common ancestor of its connections' ends. A port a
  parent owns is exposed by that parent. **Delegating** it to a child changes its
  `element` to the child, and its connections keep its ID
  ([ADR 0013](decisions/0013-ports-parents-isolation.md) §4; finding S7 until then).
  *Standard:* UML joins an outer port to a part's port with a delegation connector;
  pernocta moves the port instead, and derives the exposure.
- **Connection.** An edge from a producing port to a consuming port, with an interval of
  connection kinds and a type: what actually crosses it
  ([record-format §3.3](spec/record-format.md#33-connection),
  [ADR 0016](decisions/0016-connections-describe-themselves.md)). A request and its reply
  are two connections. *Standard:* connector (UML, architecture description languages);
  wire (wiring diagrams).
- **Connection kind.** A name in a hierarchy that makes a connection an edge of that
  kind's graph ([ADR 0015](decisions/0015-kinds-graphs-invariants.md) §3). The core's are
  `trigger` (starting something), `data` (moving a value) and `requires` (a static
  dependency, for which imports are the evidence;
  [ADR 0030](decisions/0030-two-languages-import-edges-ci-gate.md)). Packs add more.
  *Standard:* `requires` is Parnas's *uses* relation (1978) and UML's «use».
- **Graph of a kind.** Its edges are the connections whose kinds include the kind or one
  that refines it, definitely or possibly. A path in it can also step through an element,
  from an input to an output that the input affects.
- **affected_by, unmodelled.** On a producing port, one list per connection kind: the
  inputs along which paths of that kind go on through the element. Those are consuming
  ports of the same element, or, for a parent's own port, of the parent or elements
  inside it. A
  written list is exact. An absent one means any input may, and so may `unmodelled`, the
  virtual input for causes outside the model
  ([ADR 0018](decisions/0018-affected-by-lists-are-exact.md)). In templates a list is an
  upper bound. *Standard:* input–output dependency; direct feedthrough (block diagrams).
- **Relation.** Only in its mathematical sense: here, an element's input–output relation
  per kind, which of its inputs affect which outputs. It comes from `affected_by`, and a
  parent's is composed from its children's (record-format §3.9). It has a definite and a
  possible part. An edge between elements is a *connection*, never a relation
  ([ADR 0036](decisions/0036-vocabulary.md)). *Standard:* a binary relation; composition
  in the category **Rel**.
- **Invariant.** A property of the paths in one connection kind's graph
  ([record-format §3.8](spec/record-format.md#38-invariant),
  [ADR 0015](decisions/0015-kinds-graphs-invariants.md) §6). Its **shape** is one of these:
  - **`no_path`**: no path starts at a member of `from` and ends at a member of `to`. A
    path from a member back to the same member doesn't count, so when `from` and `to`
    name one set, its members are independent of one another. Over `trigger` it reads
    "A does not cause B", over `data` "B is independent of A", and over `requires` "A
    does not depend on B". *Standard:* non-reachability; a forbidden dependency
    (ArchUnit, import-linter, dependency-cruiser).
  - **`unless_through`** (with `no_path`): paths through one of these members don't
    count, so the invariant says that every path from `from` to `to` passes through them.
    *Standard:* the members separate `from` from `to` (a separator, in graph theory).
  - **`no_cycle`**: no path among the members of `within` returns to where it started.
    *Standard:* acyclicity; the acyclic dependencies principle (Martin).
- **Member.** What an invariant names: an element with its descendants (`E-…`), a port
  (`P-…`), or `kind:<element kind>`, standing for every element whose `must` kinds
  include that kind or one refining it, including elements added later. As an API
  reference, `kind:<name>` names the kind itself (§2.12). *Standard:* `kind:` members
  are tag-based rules (Nx module boundaries).
- **View.** A selection of elements to draw (`of`, `depth`, `elements`, `expanded`,
  `hidden`). It keeps no positions and is exported to LikeC4
  ([ADR 0027](decisions/0027-exported-diagrams-gui-paused.md)). A **primary** view is the
  one entering its element opens. *Standard:* view (ISO/IEC/IEEE 42010).
- **Attribute.** `attrs.<key>`, a property that a kind declares, with a type and a
  default. A new property starts as an attribute, and promoting it to a field of its own
  settles its behaviour ("attributes first", ADR 0030, amended 2026-11-17).
  *Standard:* tagged value (UML); property (Acme).
- **asserted.** `attrs.asserted = true` on a `requires` connection says the dependency is
  real although no import shows it, so D3 doesn't apply to it.
- **phase.** When an element exists or a connection is used: `build`, `load` or `run`.

### 2.4 Partial knowledge (P14)

- **Denotes.** Every declaration in the structure layer chooses a set of possible things,
  not one thing: an element a set of possible programs, a port a set of possible
  endpoints, and a connection a set of possible connections
  ([partial-knowledge §1](spec/partial-knowledge.md#1-the-principle),
  [ADR 0008](decisions/0008-declarations-denote-sets.md)). *Standard:* loose
  specification; partial models (Famelis, Salay and Chechik 2012).
- **Value level, model level.** A type is a set of values that really vary at run time
  (the value level). An interval of types is what is known about which type it is (the
  model level) (partial-knowledge §2).
- **Interval.** A model-level set, written `[must, may]` with `must ⊆ may`. `may` bounds
  everything it could be, and `must` is what it definitely is
  ([partial-knowledge §3](spec/partial-knowledge.md#3-representation-intervals-of-known-lower-and-upper-bounds),
  [record-format §2.3](spec/record-format.md#23-intervals)). `exact` is written when
  `must = may`. Absent is ⊤: `[⊥, ⊤]`, and for kinds `[∅, ⊤]`. *Standard:* the must and
  may of modal transition systems (Larsen and Thomsen 1988); the interval domain (Scott).
- **basis.** Why an interval is broad. `open` is a decision not yet made: its gaps are
  info, with an obligation. `external` is outside our control: its gaps are warnings
  (partial-knowledge §3.4).
- **Lies within.** An interval `[m₁, M₁]` lies within `[m₂, M₂]` when every set the first
  allows, the second allows too: `m₂ ⊆ m₁` and `M₁ ⊆ M₂`, for kinds after upward closure.
  Images lie within their templates, and a connection's kinds within its ports'.
  *Standard:* refinement (modal transition systems); the information order (domain
  theory).
- **Closed world, closed upwards.** A thing has the kinds its interval allows, with
  every kind those are, and no others ([ADR 0015](decisions/0015-kinds-graphs-invariants.md)
  §2). `must` is the meaning a thing has at least, and `may` the meaning it has at most.
  *Standard:* the closed-world assumption; up-sets (order theory).
- **Three-valued answer.** yes, no or unknown. A domain answers unknown where it can't
  decide, and the checker treats unknown as possible. *Standard:* Kleene's strong
  three-valued logic.
- **Definite, possible.** A property holds definitely when it holds for every set the
  intervals allow, and possibly when it holds for some. A connection is definitely an
  edge of kind *k*'s graph when *k* ∈ ↑`must`, and possibly when *k* ∈ ↑`may` only. A
  path is definite when every step of it is.
  *Standard:* necessity and possibility (modal logic).
- **Grade.** How sure a check is. For a flow from a producer P to a consumer C
  ([partial-knowledge §5](spec/partial-knowledge.md#5-checking-a-flow-four-grades)):

  | Grade | Condition | Default severity |
  |---|---|---|
  | **safe** | `may(P) ⊆ must(C)` | none |
  | **possible mismatch** | otherwise, and `must(P) ⊆ may(C)` | info for `basis = "open"`, otherwise a warning |
  | **known mismatch** | `must(P) ⊄ may(C)`, but `may(P) ∩ may(C) ≠ ∅` | a warning or an error |
  | **impossible** | `may(P) ∩ may(C) = ∅` | an error |

  Other graded findings follow the same rule. A problem that holds for every set the
  intervals allow is an error, and one that holds for only some is a warning (info for
  `basis = "open"`).
- **Legitimate, contradictory.** A model is legitimate while at least one concrete system
  satisfies every declaration in it (PK1). It is contradictory when an
  interval has `must ⊄ may` or an empty `may`. *Standard:* satisfiable, unsatisfiable.
- **Obligation.** A derived bound that a pending `open` decision has to respect. Derived
  bounds are never written back (partial-knowledge PR1). *Standard:* proof obligation.
- **Witness.** A member of one set outside another, shown to explain a mismatch.
  *Standard:* counterexample.

### 2.5 Kinds, types and packs

- **Sort.** A named hierarchy of one category: payload types, element kinds or connection
  kinds ([ADR 0015](decisions/0015-kinds-graphs-invariants.md) §1). *Standard:* sort
  (many-sorted logic).
- **Kind.** A name in the element-kind or connection-kind hierarchy
  ([record-format §3.6](spec/record-format.md#36-kind)). A record's `kinds` is an interval
  of sets of kinds. *Standard:* stereotype (UML profiles); concept (description logics).
- **refines, includes; is a.** A kind *x* that `refines` *y* is also a *y*. A kind that
  `includes` *x* makes *x* one of its own: a union of kinds named from the parent's side,
  for kinds its owner doesn't own. "Is a" follows both, transitively.
  *Standard:* subsumption; generalisation (UML).
- **Type, type expression.** What a port can carry, or a connection carries: an
  expression over `any`, `nothing`, named types, domain values and type references, with
  `|` (union), `&` (intersection), `A*` (a collection of items of type A) and `{A, B}`
  (exactly these items) ([types.md §2](spec/types.md#2-type-expressions)). Subtyping,
  `A ⊑ B`, is three-valued, sound and incomplete. *Standard:* union and intersection
  types; subtyping.
- **Abstract type, alias.** A named type with no definition, which refines others
  (`messaging.request`); and a named type standing for an expression (types.md §3).
- **Type source, boundary artifact.** A file outside the model that types reference as
  `<domain>:@<path>#<fragment>`, such as a JSON Schema or an OpenAPI document. A boundary
  artifact is a type source that defines what crosses a connection between processes or
  languages (an OpenAPI document, a `.proto` file, SQL DDL). Boundary artifacts are type
  sources, not elements ([ADR 0011](decisions/0011-type-sources.md)). *Standard:* schema;
  interface definition language.
- **Domain.** A family of sets of values with lattice operations (`top`, `bottom`,
  `meet`, `join`, and three-valued `leq` and `is_empty`), provided by a pack's code, or
  by the core for kinds and version ranges ([pack-api.md §5](spec/pack-api.md#5-domains)). A domain declares its
  **capabilities**: `set`, `binding`, `version_scheme` and `type_source`
  ([record-format §3.10](spec/record-format.md#310-domain-packs-only)). In pernocta,
  *domain* always means this; the business sense is the *problem domain*.
  *Standard:* abstract domain (abstract interpretation; Cousot and Cousot 1977).
- **Pack.** A versioned directory of pernocta TOML (kinds, templates, types, domains and
  icons), with optional pure-Python code that implements its domains
  ([ADR 0014](decisions/0014-packs.md)). Packs are installed in one user-global
  directory, listed in `pernocta.toml` with semver ranges, and pinned by
  `pernocta/packs.lock`. "Plugin" is retired as a term.
- **Registry.** The names a project can use: the core vocabulary, its packs' names and
  its own, assembled when it loads. *Standard:* signature (logic).
- **Grammar.** A Tree-sitter grammar that a language pack reads code with
  ([ADR 0020](decisions/0020-reading-code.md)).
- **Convention.** A rule in `pernocta.toml`'s `[conventions.kinds]` that whatever has
  one connection kind also has others: `trigger = ["data"]` (finding G4).

### 2.6 Templates

- **Template.** Ordinary structure (elements, ports, connections and invariants) in a
  template context, one directory per template, which other structure follows
  ([ADR 0017](decisions/0017-templates.md), [ADR 0026](decisions/0026-tree-model-and-instance-records.md),
  [record-format §3.5](spec/record-format.md#35-templates-and-instance)).
  *Standard:* pattern (graph transformation); architectural style (in Acme, a *family*).
- **Template record, participant.** A record of a template, referenced as
  `<owner>:<ID>`. A template's top-level elements are its participants: their images may
  be anywhere in the model.
- **Instance.** One use of a template: a `T-` record naming the template as
  `<owner>:<name>`. *Standard:* a match (graph transformation); a structure-preserving
  map, or homomorphism, from the template into the model.
- **Image, follows.** A record follows a template record when its `templates` holds
  `{ of, instance }`, and is then that record's image in the instance. In each instance,
  each template record has exactly one image (none is M2, two are M1), in its template's
  place (M1). Extra children, ports and connections are allowed. *Standard:* image (of a
  map).
- **Multiplicity.** How many images a template record may have in one instance, as a range
  of counts (`1`, `0..*`, `1..*`), planned by
  [ADR 0037](decisions/0037-templates-for-architectures.md); until then it is `1` for
  every record. Running copies of one element are *replicas*, an attribute, not a
  multiplicity. *Standard:* multiplicity (UML). *Family* is not a pernocta term: in Acme a
  family is a whole architectural style.
- **Conforms.** An image conforms when each of its intervals lies within its template
  record's, its outputs are affected by no more than the template allows, and, for an
  invariant, its copy is at least as strong (findings G5–G8). Definite conformance
  composes through templates that follow templates. *Standard:* architecture conformance;
  refinement.
- **Copy.** An invariant that follows a template invariant. Also: a template used without
  `templates` entries, as a starting point.
- **Using a template.** Writing an instance, and an image of each template record
  (`use_template`). *Standard:* rule application (graph transformation); a pushout
  (category theory).
- **Custom connection.** A connection that follows no template.

### 2.7 Code

- **Binding.** A link from a leaf element to code: `path:<glob>` for files, or
  `<domain>:<symbol>` for a symbol a language pack resolves
  ([record-format §2.5](spec/record-format.md#25-bindings),
  [ADR 0004](decisions/0004-bindings.md)). *Standard:* trace link; the mapping of
  reflexion models (Murphy, Notkin and Sullivan 1995).
- **Ownership, owner, tie.** Which element owns a piece of code (ADR 0004). A symbol
  binding beats a path binding. Among symbol bindings the innermost bound definition
  wins, and among path bindings the most specific glob. Code that two elements tie for is
  ambiguous (D8). *Standard:* the part-of relation (relation partition algebra; Krikhaar
  1999).
- **Code index.** What the language packs find in the files they read: definitions, their
  canonical names, and imports. It is derived, and never the source of truth. FOUNDING §7
  called it the *index*. Derived data kept between runs lives in `pernocta/.cache/`,
  git-ignored and never read as input; ADR 0001's SQLite working store isn't built.
- **Import.** A statement in code that names another module or symbol: the evidence for
  `requires` (ADR 0030 §2).
- **Lifting, lifted edge.** Lifting raises each import to the elements that own its two
  ends. An import between code owned by two different elements is a lifted edge, from the
  importer's owner to the owner of what it names (ADR 0030 §4). Imports of external code,
  or of code without a single owner, aren't lifted. *Standard:* lifting (relation
  partition algebra; Krikhaar 1999); a quotient of the import graph.
- **Place.** An element and a file, where D10's paths run. An import is a step from where
  it is written to where what it names is defined, and the places of one file reach one
  another (ADR 0030, amended 2026-11-17).
- **Declared graph, extracted graph.** The `requires` graph given by the model's
  connections, and the one given by the lifted imports. *Standard:* the high-level model
  and the source model (reflexion models).
- **Drift.** A disagreement between the model and the code: the code outside what the
  model declares (partial-knowledge §1, P2). Drift findings are the D-codes.
  *Standard:* architectural drift and erosion (Perry and Wolf 1992); in their terms, an
  import an invariant forbids (D10) is erosion. In the terms of reflexion models, a
  lifted edge that no connection covers (D2) is a *divergence*, and a connection that no
  import supports (D3) an *absence*. An edge in both is a *convergence*.

### 2.8 Requirements

- **Requirement.** A Markdown file in `pernocta/requirements/`, named `<ID>-<slug>.md`,
  with front matter `id`, `title` and `kind`, and optionally `parent` and `references`
  ([record-format §7](spec/record-format.md#7-requirement-files)). Requirements are
  edited by hand.
- **Section.** A heading in a requirement, referenced as `R-…#<slug>`.
- **Reverse-link block.** The block pernocta generates in a requirement, listing what
  satisfies it (RL2).
- **Coverage gap.** A requirement that nothing satisfies (D6).

### 2.9 Checks

- **Load error.** A problem that stops a file from loading. pernocta writes nothing until
  it is fixed. Load errors have no codes
  ([record-format §6](spec/record-format.md#6-loading-and-validation)).
- **Finding.** A problem that `check` reports while the model still loads, with a code,
  a severity, a message and a location. *Standard:* result (SARIF); diagnostic (LSP).
- **Severity.** `error`, which fails `check` (exit code 1), `warning` or `info`.
  *Standard:* SARIF's levels error, warning and note.
- **Graded finding.** A finding whose severity follows its grade (§2.4): the G-codes;
  D1, by the element's lifecycle; and D2, D3 and D10, by both.

### 2.10 Measures

- **Reachable pairs, propagation cost.** Over the non-external elements of one graph,
  the reachable pairs are the ordered pairs (a, b) where a reaches b, each element
  reaching itself. The propagation cost is their number over the number of all ordered
  pairs ([ADR 0034](decisions/0034-vertical-slices-cli-first.md) §7). *Standard:*
  propagation cost (MacCormack, Rusnak and Baldwin 2006): the density of the visibility
  matrix.
- **Cycle.** In the measures, a group of two or more elements that all reach one another.
  *Standard:* a strongly connected component.
- **Level, slack.** An element's place in the order of one kind's graph, at one cut of the
  containment tree. With each cycle collapsed to one node, an element's level is the
  length of the longest path that starts at it, so level 0 has no edge out. No element
  reaches another on its own level. It could sit as high as the longest path up to it
  allows, so its possible places form an interval, its slack. Guided `init` proposes
  layers from levels ([ADR 0038](decisions/0038-init-as-pattern-matching.md)).
  *Standard:* the levels of Parnas's uses hierarchy (1978); longest-path layering. Each
  level is an antichain, and there are as few levels as the longest path allows (Mirsky
  1971).
- **Edges between siblings.** Edges between two children of one parent, or between two
  top-level elements.
- **Undeclared.** The number of D2 findings: lifted edges that no connection covers.
- **Records per thousand lines, ceremony budget.** Model records per thousand lines of
  bound code. The targets are at most 3 for a coarse model, and at most 15 for one with
  ports and connections on its boundaries ([ADR 0031](decisions/0031-measurement-before-features.md) §2).
- **Friction log.** Dated entries on what using pernocta was like: the input to every new
  ADR ([docs/friction-log.md](friction-log.md), ADR 0031 §1).

### 2.11 Vertical slices (ADR 0034)

- **Layer.** A parent whose children are slices, with an API that is the only way across
  it ([ADR 0034](decisions/0034-vertical-slices-cli-first.md) §3). pernocta's are the
  interfaces (the CLI and the MCP server) and the operations. *Note:* in the usual sense
  (Buschmann et al. 1996) a layer is a band of levels (§2.10) in an order by dependency. ADR 0034's layers
  needn't be ordered by `requires`: pernocta's two both require the API, and neither
  requires the other.
- **Slice.** One feature from end to end within its layer: deleting the feature deletes
  the slice, and nothing else changes. Siblings never require siblings (ADR 0034
  rule 1). *Standard:* vertical slice (Bogard 2018).
- **API, kernel.** `pernocta.api`, the only way between the layers and where slices
  register; and `pernocta.core`, below both layers.
- **Registration.** A slice describing its operations to the API as data, so that the
  interfaces present them without naming the slice (ADR 0034 rule 3).
  *Standard:* inversion of control.
- **Operation.** One registered unit of the API: its name, parameters, result type, text
  and whether it writes ([api.md §10](spec/api.md#10-registration)).
- **Interface.** A way people and agents reach the operations: the command line or the
  MCP server.

### 2.12 The API, versions and integrations

- **Session.** An open project, through which operations run
  ([api.md §2](spec/api.md#2-sessions)).
- **Reference.** How an operation names a record: an ID, a path, a registry name with
  its sort (`kind:c4.component`), a view (`view:root`) or a template record reference;
  `<ref>@<rev>` names a record as it was at a git revision ([api.md §3](spec/api.md#3-references)).
- **State, comparison.** The project at a revision, and two states compared: the records
  changed, the findings added and resolved, and the measures
  ([ADR 0029](decisions/0029-structural-diffs.md)).
- **Versions.** Three semver versions ([ADR 0035](decisions/0035-versions.md)): the
  format, written as `format` in every file and read only when exact (`0.18.0`); the
  core API (`0.1.0`); and the pack API (`0.1.0`).
- **Integration.** A guided connection to an external tool or service, such as an agent
  host (`pernocta mcp register`) or CI, following P5: detect, propose, apply, verify,
  remove. A pack declares one in an integration manifest
  ([record-format §9.4](spec/record-format.md#94-integration-manifests)).

## 3. Codes

### 3.1 Prefixes

| Codes | What they are | Defined in | Shares a prefix with |
|---|---|---|---|
| P1–P14 | Principles | [FOUNDING §3](FOUNDING.md#3-principles) | |
| S1–S10 | Findings: structure | [record-format §6](spec/record-format.md#6-loading-and-validation) | |
| D1–D10 | Findings: drift and references | record-format §6 | structure-format D-1–D-22, told apart by the hyphen |
| G1–G10 | Findings: graded | record-format §6 | |
| K1–K16 | Findings: packs, registry and kinds | record-format §6 | |
| M1–M3 | Findings: template mappings | record-format §6 | quakelog's milestones M0 and M1 |
| RQ1–RQ3, RL2 | Findings: requirement files and links | record-format §6 | RL2 is also structure-format RL2, with the same meaning |
| SF1–SF4 | Principles of the structure model | [structure-format §1](spec/structure-format.md#1-purpose-and-layering) | |
| D-1–D-22 | Decisions of the structure model, many superseded by ADRs | [structure-format §0](spec/structure-format.md#0-decisions-so-far) | findings D1–D10 |
| PK1–PK4, PR1–PR3, PT1–PT4 | Rules of partial knowledge, propagation and ports | [partial-knowledge](spec/partial-knowledge.md) §1, §4, §6 | |
| RL1–RL4 | Rules of requirement links | [structure-format §10](spec/structure-format.md#10-links-between-requirements-and-structure-d-6) | finding RL2, with the same meaning |
| T-1–T-11 | Decisions on types | [types.md §0](spec/types.md#0-decisions) | `T-` instance IDs, which have eight characters after the hyphen |
| C1–C11 | Rules of the canonical form | [record-format §5](spec/record-format.md#5-canonical-form-of-model-files) | the C4 model, a name; `C-` connection IDs |
| E1–E7 | Lessons from the LikeC4 draft, historical | [structure-format §11](spec/structure-format.md#11-likec4-concrete-syntax-superseded-by-adr-0002) | |
| rules 1–4 | Vertical slices | [ADR 0034](decisions/0034-vertical-slices-cli-first.md) §3 | |
| Q1, Q2, … | Open questions, local to their document | | |

### 3.2 Findings

The condition in record-format §6 is normative; the short names are labels. *Graded*
means an error when the problem holds for every set the intervals allow, and otherwise a
warning, or info for `basis = "open"` (§2.4).

| Code | Severity | Short name | Reported for |
|---|---|---|---|
| S1 | info | not canonical | A valid file not in canonical form, after a hand edit or a merge; the next write rewrites it |
| S2 | error | containment cycle | A cycle through `parent`, once per group |
| S3 | warning | duplicate name | Two children of one parent, two ports of one element, or two views with one name |
| S4 | warning | view entry without effect | An `expanded` element the view doesn't draw, or a `hidden` one it wouldn't draw anyway |
| S5 | error | wrong port direction | A connection whose `from` doesn't produce, or whose `to` doesn't consume |
| S6 | error | parent with bindings | An element with both children and bindings |
| S7 | info | port not delegated | A port a parent owns, not yet handed to a child |
| S8 | warning | malformed `affected_by` | On a consuming port, naming something else than consuming ports of the element or inside it and `unmodelled`, or for a kind the port can't carry |
| S9 | warning | unbacked `affected_by` | A list on a port a parent owns: a claim no code backs until the port is delegated |
| S10 | warning | primary view conflict | Two primary views of one element, or a primary view of no element |
| D1 | by lifecycle | binding names nothing | A symbol its pack resolves to nothing, or a glob that matches no file. Info while early, an error from `implementation` to `deprecated`, a warning without a status; at most a warning when the pack can't tell |
| D2 | warning, info | undeclared dependency | A lifted edge with no `requires` connection between its elements or their ancestors. Info when a covering connection only may be `requires`, or an element is early |
| D3 | warning, info | unsupported connection | A definite `requires` connection with no lifted edge from the source's subtree to the target's, unless `attrs.asserted = true`. Info while some imports are unknown, or an element is early |
| D4 | info | unmapped code | A file a language pack includes, with top-level definitions no binding covers |
| D6 | info | coverage gap | A requirement that no element or invariant satisfies |
| D7 | error | broken reference | A reference to a record, requirement, section, file, heading, name or instance that doesn't exist |
| D8 | warning | ambiguous binding | Code that two elements' bindings tie for (ADR 0004) |
| D9 | error | binding nothing can check | A binding whose domain has no working implementation, or whose grammars can't be loaded |
| D10 | error, warning, info | forbidden dependency | An invariant over `requires`, or a kind refining it, broken by the lifted imports. An error along definite steps; a warning when the path enters an element through one file and leaves through another; info while an element on it is early |
| G1 | graded | connection kinds outside their ports' | A connection's kinds that don't lie within its ports' kinds |
| G4 | graded | convention not met | A port or connection lacking the kinds a convention requires |
| G5 | graded | image kinds outside the template's | An image's kinds that don't lie within its template record's |
| G6 | graded | image type outside the template's | An image's type that doesn't lie within its template record's |
| G7 | error, warning | image affected by more | An image's output affected by more inputs than its template allows: an error for a written list, a warning for an absent one |
| G8 | error | weaker invariant copy | A copy weaker than its template invariant; a warning where it is unknown whether its kind is broader |
| G9 | graded | type mismatch | A connection's type against its ports' types: impossible is an error, a known mismatch a warning, a possible mismatch a warning or info |
| G10 | error, warning | invariant violated | An invariant violated in the model's graph: an error along definite connections and steps, otherwise a warning |
| K1 | error | unusable icon | An icon that isn't a graphics-only SVG, or that leads outside its owner's root |
| K2 | error | pack unavailable | A pack listed or required but not available; what it provides is unknown |
| K3 | error, warning | pack not declared | A name from a pack its user doesn't declare: an error in the project, a warning in a pack |
| K4 | error | hierarchy cycle | Kinds that refine each other in a cycle, or types refined or defined through each other |
| K5 | error | wrong sort | A name of the wrong category or sort, such as an element whose kind is a type |
| K6 | error | capability not declared | A domain used for a capability it doesn't declare |
| K7 | warning, error | unusable pack directory | A pack directory that can't be used; an error when the chosen pack fails to load |
| K8 | error | no version satisfies | An installed pack whose ranges no installed version satisfies |
| K9 | warning | lock missing | No `packs.lock`, or one out of date |
| K10 | error | lock mismatch | A locked version not installed, or whose content differs from the lock |
| K11 | info | capability not implemented | A capability the pack declares but its code doesn't implement; its values are unknown |
| K12 | error | unusable pack code | A forbidden import, an unsupported pack API, a failed import or entry function, or an undeclared registration |
| K13 | info | unused pack | A listed pack whose names nothing uses |
| K14 | error | conflicting defaults | A kind inheriting different defaults for one attribute, and declaring none itself |
| K15 | error, warning | grammar unavailable | A grammar pernocta doesn't have (error), or one not yet fetched (warning) |
| K16 | error | pack settings refused | A `[pack.<id>]` table its pack refuses |
| M1 | error | broken mapping | An entry whose `of` isn't in its instance's template, two images of one template record in one instance, or an image outside its template's place |
| M2 | warning | incomplete instance | An instance with no image of some of its template's records, once per instance |
| M3 | error | template follows itself | A template that follows itself, directly or through other templates |
| RQ1 | warning | unknown front matter | A requirement front-matter key record-format §7.1 doesn't define |
| RQ2 | warning | file name mismatch | A requirement file not named `<its ID>-<slug>.md` |
| RQ3 | error | requirement cycle | Requirements whose `parent`s form a cycle |
| RL2 | warning | stale reverse links | A requirement's generated block that doesn't match the model; `pernocta format` rewrites it |

### 3.3 Principles

[FOUNDING §3](FOUNDING.md#3-principles). Changing one takes an ADR.

| Code | Principle |
|---|---|
| P1 | Each layer is the source of truth for one thing |
| P2 | Drift is shown, never silently reconciled |
| P3 | Plain text in the repository is the source of truth |
| P4 | Connect, don't rebuild |
| P5 | Integration is guided, incremental and non-invasive: detect, propose, apply, verify, remove |
| P6 | The API is the product |
| P7 | The core is deterministic |
| P8 | Humans approve intent |
| P9 | Incomplete is a valid state |
| P10 | Language-, format- and protocol-agnostic core |
| P11 | Structure kinds are extensible |
| P12 | Low ceremony or nothing |
| P13 | The project stays useful without pernocta |
| P14 | Declarations denote sets |

### 3.4 Rules

| Code | Rule | Defined in |
|---|---|---|
| SF1 | Structure is formal: an element or connection means only what its kind, attributes and references say | structure-format §1 |
| SF2 | Anything that can't be formalised goes in a requirement | structure-format §1 |
| SF3 | Never shoehorn: saying less in a record's fields means a larger set, and checks never demand more of them; the list of records is closed (P14) | structure-format §1 |
| SF4 | Kinds are language-neutral | structure-format §1 |
| PK1 | Legitimacy is satisfiability | partial-knowledge §1 |
| PK2 | Defaults are the top set (⊤), for a record's fields; the list of records is closed | partial-knowledge §1 |
| PK3 | Knowledge narrows sets | partial-knowledge §1 |
| PK4 | Perfect knowledge is singletons | partial-knowledge §1 |
| PR1 | Derived bounds are never written back | partial-knowledge §4 |
| PR2 | Propagation is monotone | partial-knowledge §4 |
| PR3 | Flow through an element is not assumed | partial-knowledge §4 |
| PT1 | Every connection attaches to ports | partial-knowledge §6 |
| PT2 | The most general port has kinds and type absent | partial-knowledge §6 |
| PT3 | A fresh port per connection, written out | partial-knowledge §6 |
| PT4 | Binding narrows ports | partial-knowledge §6 |
| RL1 | The forward link, `satisfies`, is the source of truth | structure-format §10 |
| RL2 | The writer regenerates the reverse-link block; a stale one is finding RL2 | structure-format §10 |
| RL3 | A broken heading slug is D7 | structure-format §10 |
| RL4 | Requirements are edited by hand, and their references are checked as drift | structure-format §10 |
| T-1 | Dependencies are ports and connections (now `requires` connections, ADR 0030) | types.md §0 |
| T-2 | Connections carry types | types.md §0 |
| T-3 | Templates bound the connections that follow them | types.md §0 |
| T-4 | A port has one job, in one direction, with one type | types.md §0 |
| T-5 | JSON payload types are JSON Schemas | types.md §0 |
| T-6 | Names are snake_case | types.md §0 |
| T-7 | Superseded by T-9 | types.md §0 |
| T-8 | Registry names put the owner first | types.md §0 |
| T-9 | Connection kinds are a field, not part of types | types.md §0 |
| T-10 | Invariants are properties of paths in one kind's graph | types.md §0 |
| T-11 | An absent type is not knowledge | types.md §0 |
| C1 | UTF-8, LF line endings, a final newline, no tabs, no trailing whitespace | record-format §5 |
| C2 | The two header lines, then `format` | record-format §5 |
| C3 | Records as `[[<type>]]` blocks, sorted by key | record-format §5 |
| C4 | Fields in the order of §3, then dotted tables; defaults left out | record-format §5 |
| C5 | Bare keys where possible | record-format §5 |
| C6 | Literal or basic strings, and which escapes | record-format §5 |
| C7 | Integers, floats and booleans | record-format §5 |
| C8 | Empty arrays left out, except where empty isn't the default | record-format §5 |
| C9 | Sets sorted, lists in order | record-format §5 |
| C10 | Inline tables written `{ k = v, k2 = v2 }` | record-format §5 |
| C11 | Type expressions, domain values and JSON Schemas in canonical text | record-format §5 |
| ADR 0034 rule 1 | Siblings never require siblings | ADR 0034 §3 |
| ADR 0034 rule 2 | Across layers, through the API | ADR 0034 §3 |
| ADR 0034 rule 3 | Slices register themselves | ADR 0034 §3 |
| ADR 0034 rule 4 | Registering is cheap | ADR 0034 §3 |

structure-format's decisions D-1 to D-22 and its lessons E1 to E7 are history, kept in
that document; where an ADR covers the same ground, the ADR holds.

### 3.5 IDs

| Prefix | Record |
|---|---|
| `E-` | element |
| `P-` | port |
| `C-` | connection |
| `R-` | requirement |
| `V-` | view |
| `I-` | invariant |
| `T-` | template instance |

### 3.6 API errors and exit codes

[api.md §6](spec/api.md#6-errors):

| Error | Raised when |
|---|---|
| `ProjectNotFound` | No `pernocta/pernocta.toml` in the start directory or above |
| `ProjectLoadError` | The model, its configuration or its lock can't be loaded |
| `UnknownReference` | A reference names nothing |
| `UsageError` | Arguments that don't make sense |
| `AlreadyExists` | `init` into a directory with a `pernocta/`, or `install_pack` over a different pack with the same version |
| `StaleWrite` | A file changed after the operation read it |
| `FetchFailed` | Grammars couldn't be downloaded |
| `InvalidChange` | A write that would leave the project unable to load, or a removal of a record others refer to |

[cli.md §3](spec/cli.md#3-output-and-exit-codes): exit code 0 is done (for `check`, no
error among the findings shown); 1 is an error among the findings shown, or a file that
`format --check` finds not canonical; 2 is a usage error, a reference naming nothing, or a
project that can't be loaded.

### 3.7 Retired, renamed and planned codes

- **G2, G3**: retired with protocols ([ADR 0017](decisions/0017-templates.md)), and never
  reused.
- **Renamed on 2026-11-20** ([ADR 0036](decisions/0036-vocabulary.md)), so that no rule
  shares a code with a finding: structure-format's principles S1–S4 are SF1–SF4, and
  partial-knowledge's rules K1–K4 are PK1–PK4. ADR 0032's D10 and D11 are D11 and D12,
  since D10 is forbidden dependency. D3, once "unsupported relation", is "unsupported
  connection". Friction-log entries before that date keep the old names.
- **Planned and not implemented.** Reserved here so that no other change takes them:

  | Code | Finding | Planned by |
  |---|---|---|
  | D5 | An orphaned element: bound, but connected to nothing | [the phase 2 plan](phases/phase-2-engine-cli-mcp.md) |
  | D11 | A requirement or section that no test verifies | [ADR 0032](decisions/0032-tests-verify.md) |
  | D12 | A test element that verifies nothing | ADR 0032 |
  | M4 | A child of a closed template element's image that images none of the template element's children | [ADR 0037](decisions/0037-templates-for-architectures.md) |
  | M5 | An instance's `order` that doesn't list exactly the images of its ordered record | ADR 0037 |
  | G11 | A connection crossing between two siblings' subtrees that no summary connection between the siblings holds; with the smallest summary that would | [ADR 0039](decisions/0039-apis-as-types.md) |
  | G12 | A consuming summary port whose type the ports it summarises don't cover, or a summary connection with a `must` kind no connection under it has | ADR 0039 |
  | G13 | A reply whose type doesn't lie within the replies to the requests it answers | ADR 0039 |
  | G14 | A producing summary port's `affected_by` list that disagrees with the relation composed from the ports it summarises | ADR 0039 |

  ADR 0039 also plans to retire S7 (a port not delegated) and S9 (an unbacked
  `affected_by`), when a parent's ports become summaries.

- **M0, M1** in quakelog's plan are milestones, not findings.

## 4. Terms not yet implemented

From accepted ADRs not yet implemented (0037 to 0039): agreed, but not yet in the specs or
the code. Each moves into §2 when its ADR's part is implemented, and is listed here so that
it isn't used meanwhile in another sense.

- **Repeated record, image reference** ([ADR 0037](decisions/0037-templates-for-architectures.md)).
  A template record whose multiplicity allows more than one image; and, in a copy of a
  template invariant, a reference to a template record that stands for all its images in
  the copy's instance, including images added later.
- **Closed** (ADR 0037). A template element whose images have no children but images of
  its own template children (M4).
- **Per-image invariant** (ADR 0037). A template invariant checked once for each image of
  one repeated element: its references inside that element stand for that image's parts,
  and a reference to the element itself for its other images. *Standard:* a universally
  quantified variable used in several places of one formula; dependency-cruiser's `$1`.
- **Ordered, position** (ADR 0037). A repeated element whose images form a sequence, kept
  in its instance's `order`, with invariants by position.
- **Primitive** (ADR 0037). One of the small templates of the architecture pack (layers,
  pipeline, independent parts, hub, gateway, modules, inversion), which compose into
  architectures. *Standard:* architectural style (Shaw and Garlan 1996).
- **Candidate** ([ADR 0038](decisions/0038-init-as-pattern-matching.md)). A template that
  guided `init` matches to the children of one parent, graded by the edges it explains
  and those that would break it. *Standard:* architecture recovery; inexact graph
  matching.
- **Channel** (ADR 0038). A concurrency primitive, such as a queue, an event bus or a
  thread's target, that extraction treats as a node of its own, named by where it is
  created. *Standard:* allocation-site abstraction (points-to analysis).
- **Boundary** (ADR 0038). The extracted edges between the directory guided `init` is
  given and the code outside it: the directory's dependencies, the definitions it exposes
  and the files that use them. Not a boundary artifact (a type source).
- **Summary port, summary connection, lies under** ([ADR 0039](decisions/0039-apis-as-types.md)).
  Every port a parent owns, which stands for its children's ports that cross its boundary
  instead of waiting to be delegated; and a connection with a summary port at one end or
  both, which bounds every connection that lies under it, between the two ends' subtrees
  (G11). A summary is the sum of the connections under it: its kinds and its type are the
  unions of theirs.
- **Siblings, crosses** (ADR 0039). A connection's siblings are the two children of the
  lowest common ancestor of its ends that contain them; a connection that isn't between
  them crosses between their subtrees, and lies under a summary connection between the
  siblings. Where nothing connects two siblings, nothing connects their subtrees (G11).
  *Standard:* each level a reflexion model of the one below (Murphy, Notkin and Sullivan
  1995); collapsing a parent's children onto it is a graph homomorphism.
- **Summarises** (ADR 0039). The ports a summary port summarises, for one of its summary
  connections, are those of its element's descendants at the inner ends of the
  connections under that one; derived, never stored. Not an invariant's *members*.
  *Standard:* UML's delegation connectors.
- **Coverage** (ADR 0039). A consuming summary port is covered when the ports it
  summarises together accept everything its type allows: an API's server handles every
  operation. A summary connection is covered when every kind it must have is one that a
  connection under it has (G12).
  *Standard:* a function from a sum is a product of functions, (A + B) → C ≅
  (A → C) × (B → C).
- **Answers, replies** (ADR 0039). A reply connection names the request connection it
  `answers`, and a pack's domain gives the `replies` to a set of requests. *Standard:* a
  dependent function type, Π r : Request. Response(r).
