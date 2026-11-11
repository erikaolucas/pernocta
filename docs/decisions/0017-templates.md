# ADR 0017: Templates replace protocols; parents may overlap

**Status:** accepted (2026-10-22, project owner). §4 was revised the same day, while
implementing it: kinds within a bound use the same closed-world inclusion as everywhere
else, rather than a separate rule that admitted specialisations. Amended by
[ADR 0018](0018-affected-by-lists-are-exact.md): an image's written
`affected_by` list naming an input its template doesn't allow is an error (§5).
Partly superseded by [ADR 0026](0026-tree-model-and-instance-records.md): §2 (instance roots, `root` in entries) and §7 (several parents). An instance is a `T-` record that entries name, and containment is a tree. The rest stands.
**Supersedes:**
- [ADR 0016](0016-connections-describe-themselves.md) §2 and §3 (protocols constrain
  connections), and the protocol fields of its §1. Its central point stands: a connection
  holds its own kinds and payload type.
- types.md T-3 (protocols bound the connections that implement them)

**Amends:**
- [ADR 0005](0005-directory-layout.md): `pernocta/templates/` is added and
  `model/protocols.toml` removed
- [ADR 0013](0013-ports-parents-isolation.md) §4: an element may have several parents
- [ADR 0014](0014-packs.md) §1: packs may contain templates, and no longer contain protocols
- [ADR 0015](0015-kinds-graphs-invariants.md):
  - §1: protocols are no longer a sort
  - §7: role and message kind requirements become template kinds

## Context

A protocol record describes a small piece of structure indirectly: roles stand for
elements, messages for connections, and `role.<r>` and `message.<m>` restate, in a syntax
of their own, the intervals that elements and connections already have. Building blocks
(structure-format §6: MVC, a queue, a client and a server) need the same thing, plus the
ports and invariants that protocols can't express.

Writing the piece of structure itself, as ordinary elements, ports, connections and
invariants, says all of this with records that already exist. An element that follows it
is checked by one rule: what it declares lies within what the template declares (P14).

Two things stand in the way. A template must be general, so everything it constrains must
be an interval, including an element's kind. And an
element must be able to follow several templates at once. That includes the same template
several times, as when A, B and C each talk to the other two over one protocol, which an
element with only one parent can't express.

## Decision

### 1. Templates are structure in contexts of their own

- **A template context** is a set of `element`, `port`, `connection` and `invariant` records
  in the usual files. It lives in a pack's `templates/` directory, or in the project's
  `pernocta/templates/`. Every element in it is a template element; a top-level one is a
  **template root**.
- **Template records are referenced as `<owner>:<ID>`:** the pack's ID, or `custom` for the
  project's templates (`messaging:E-…`, `custom:E-…`). IDs are local to their context.
- **Template elements have no `binds`.** They are never planned, orphaned or unmapped (P9),
  and their graphs are separate from the model's: the model's invariants never see them.
- **A template context is checked for definite errors only.** Templates are general on
  purpose, so possible mismatches inside them are expected. A template that nothing could
  instantiate is an error.
- **Templates may follow templates.** A template record may have `templates` entries (§2),
  into its own context or another, and is checked like any image, for definite errors
  only. This is not refinement:
  - **Nothing is inherited.** A record answers only to the templates it names.
  - **Following is not transitive as a declaration:** if X follows T and T follows M, X
    doesn't name M and isn't checked against it.
  - **Definite conformance composes.** If X conforms to T and T conforms to M, both with
    no possible mismatch and with complete instances, X conforms to M through the composed
    mapping: each comparison in §3–§6 is transitive. Weaker grades don't compose. If X has
    no certain mismatch with T, nor T with M, X may still certainly mismatch M. For
    example, with types A and B disjoint, X is exactly A, T's type is at most `A | B`, and
    M's is at most B.
  - **No record may follow a template whose subtree contains it,** directly or through
    other templates. Its images would need images of themselves without end, so such a
    cycle through `templates` is an error.

### 2. Instances: a `templates` field on every record type

Elements, ports, connections and invariants gain `templates`, a set of entries:

| Key | Meaning |
|---|---|
| `of` | The template record this record is an image of |
| `root` | The instance root: the element whose entry has `of` set to this template's root. Omitted exactly when `of` is a template root, because then this element is the instance root |

An element that is an instance root of template *T* starts an **instance** (the element,
*T*). Within it, the mapping runs down the template:
- **Elements:** each child *c* of a template element *p* has exactly one image. That image
  must have the image of *p* among its parents. The children of *T*'s root are images whose
  parent is the instance root.
- **Ports:** each port of a template element has exactly one image, owned by that element's
  image, with the same `direction`.
- **Connections:** each template connection *p → q* has exactly one image, from the image
  of *p* to the image of *q*.
- **Invariants:** each template invariant has exactly one image, a copy (§6).

The rules for the mapping as a whole:
- **Every image says what it images.** The mapping is the `templates` entries, by ID. It is
  never inferred from names, which play no part: an image may be named differently from its
  template. Every record that depends on a template names its context in its own entry
  (`<owner>:<ID>`).
- **Extras are allowed.** An instance element may have children, ports and connections
  that are images of nothing, or images in other instances.
- **An element may follow several templates**, and so may a port. It must conform to each
  of them (§3). A client can be the client in a client-server instance and a browser
  instance root at once.
- **Missing images and broken mappings:**
  - A template record with no image in an instance is a warning: the instance is
    incomplete (P9).
  - Two images in one instance are an error.
  - So is an image in the wrong place: a port on the wrong element, a connection between
    the wrong ports, or a `direction` that differs.

*Why `root` is needed:* without it, the mapping would have to be inferred, which is a
search. In the example below, A, B and C each image both U and V. At the element level,
the entries fit two ways: X, Y and Z can take A, B and C as U, V in either order around the
ring. Only the connections can tell the two apart, and an incomplete instance (P9) may not
have them yet. With `root`, every entry is checked on its own, in one pass: entries are
grouped by root and template record, each group's size is counted (none: missing; two or
more: duplicates), and each image is compared with its template. Every problem becomes a
finding, nothing stops at the first, and the result doesn't depend on order.

### 3. Conformance: every interval lies within its template's

For each record and the template record it is an image of:

| Record | Compared |
|---|---|
| element | `kinds` (§4) |
| port | `direction` (equal), `kinds` (§4), `type`, `affected_by` (§5) |
| connection | `kinds` (§4), `type` |
| invariant | §6 |

**Grading follows partial-knowledge §5.** The requirement is that the record's actual value
lies within the template's interval:
- if it does for every value the record's interval allows, the record conforms
- if it does for none (the two intervals are disjoint), that's an error
- otherwise it's a possible mismatch: a warning, or info when `basis = "open"`

Absent fields are `[⊥, ⊤]`, so they are possible mismatches until they are narrowed. That
is noisy on purpose, as absent port types are (types.md T-11).

**Not compared in v1:** names, `version`, `language`, `language_version`, `phases`, `phase`,
`binds`, `satisfies` and `attrs`. A template's own `version` is its version. It says nothing
about the versions of its instances, which may represent something else entirely.

**Projects interpret, pernocta validates.** A project may make its own kinds and types
satisfy a template, through `includes`, `refines` and type definitions. pernocta's job is
to check that the interpretation holds.

### 4. Kinds: element kinds are intervals, and bounds use inclusion

- **Element `kind` becomes `kinds`**, an interval of sets of element kinds, like
  connections' kinds. The default is `[∅, ⊤]`; every element is a `unit` whatever its kinds
  say. This replaces `role.<r>.kinds`: a template element's `kinds` say what its images
  must be.
- **Kinds within a bound use ADR 0015 §2's inclusion.** A template's kinds bound its
  images', as a port's bound its connections'. Every set of kinds the bounded record may
  have must include the bound's `must` and be included in its `may`, both closed upwards.
  - **`must` is the meaning a thing has at least, `may` the meaning it has at most.**
  - **A more specific kind adds meaning,** so it lies outside an upper bound that doesn't
    list it. If U and V both refine A and B, an instance of exactly U is outside a template
    of exactly V. A template of `{ may = ["U"] }` admits A, B, both, or neither, but not V,
    and nothing more specific than U.
  - **What every element is, `unit`, always lies within the upper bound.** For connections,
    an empty set of kinds is a connection with no specific meaning, and also always lies
    within it.
  - **A template that admits refinements says `must` and leaves `may` open:**
    `{ must = ["data", "trigger"] }` admits any kind that is both, however specific.
- **This is containment of intervals,** as for types (§3), so it is reflexive and
  transitive. An instance copied from its template conforms, and a template conforming to
  one that conforms to a third conforms to the third.
- **An instance's connections are edges only in graphs its template's could be in,** so
  the template's invariants hold for the reasons they hold in the template.
- **A kind gaining a parent never takes an instance out of its template.** That parent
  joins the template's closure too, since everything the instance has lies inside it.

### 5. `affected_by`: the instance's relation lies within the template's

For each image of a template output port, and for each connection kind *k*:
- **The instance's rule.** The inputs that may affect the image along *k* (the relation the
  model composes, ADR 0015 §5) must be among:
  - the images of the inputs that may affect the template port along *k*
  - and, if the template's relation includes `unmodelled`, `unmodelled` and any inputs that
    image nothing in this instance
- **For example,** if template output O may be affected by template inputs U, V and W, the
  image of O may not be affected by the image of template input T.
- **The template's `unmodelled` is what admits extras.** It says the output may depend on
  things the template doesn't show. An absent template list includes every input and
  `unmodelled`, so it admits anything.
- **These findings are possible mismatches, never errors.** Lists are upper bounds, so a
  list wider than the template's means the output *may* depend on more. A definite
  violation needs definite information, such as dependencies extracted from code (as for
  invariants, ADR 0015 §6).

### 6. Invariants are copied, and may be strengthened

A template's invariants are copied into each instance, each copy with a `templates` entry.
User-added and templated invariants are then the same kind of record, checked the same
way. A copy conforms when it is at least as strong as the template:

| Field | The copy's value |
|---|---|
| `shape` | The same |
| `kind` | The template's kind, or a kind it refines: a larger graph |
| `from`, `to`, `within` | Supersets of the images of the template's |
| `unless_through` | A subset of the images of the template's |

A copy weaker than the template is an error, and a missing copy is a warning (§2).

### 7. Elements may have several parents

- **`parent` becomes `parents`**, a set of `E-` IDs; none means top level. Containment is a
  directed acyclic graph; a cycle is still S2.
- **A port is exposed by every element that contains its owner and doesn't contain the
  other end of the connection.** In a tree, that is ADR 0013's rule: the owner's ancestors
  strictly below the lowest common ancestor. A parent still shows exactly the connections
  that leave it.
- **Composition is unchanged:** a parent's relation is composed along the connections whose
  ends both lie inside it.
- **Names are unique among each parent's children.** Today an element's names along its
  ancestors give it one path, which the CLI and MCP accept as an address
  (`quakelog.event_store`, record-format §2.1). With several parents, an element has one
  path through each: A in W and in X is both `w.a` and `w.x.a`.
  - Each path still names exactly one element, since each step picks the one child of that
    name.
  - Files hold IDs only, so comparisons are always by ID. Paths given to the CLI or MCP are
    resolved to IDs first.
  - Where output shows an element by path, it shows the shortest. Among paths of equal
    length, it shows the one whose IDs, compared from the top down, are earliest.
- **`binds` stay on leaves**, as before.
- **Views may hide instance roots**, which are recognisable by their template-root entries.
  Instances keep a place for the views a user wants of them, without cluttering others.

### 8. Protocols are removed

- **Removed:**
  - the `protocol` record type and `protocols.toml`, in projects and packs
  - protocols as a sort, and protocol values (`http@1.1`)
  - `protocol` and `role` on ports, and `protocol` and `message` on connections
  - `over`, `compatibility` and a protocol's `version_scheme`
- **Layering is a matter of types:** what TCP carries over IP is said by the connections'
  types.
- **Sequences are deferred**, as a real feature. They will order a template's connections.

## Example

A, B and C, inside W, each talk to the other two using the project's template `peer_link`:
U and V, with a connection each way. X, Y and Z are instances wrapping each pair.

```toml
# pernocta/templates/elements.toml
[[element]]
id = "E-T0000000"
name = "peer_link"

[[element]]
id = "E-T000000A"
kinds = { must = ["c4.component"] }
name = "u"
parents = ["E-T0000000"]

[[element]]
id = "E-T000000B"
kinds = { must = ["c4.component"] }
name = "v"
parents = ["E-T0000000"]

# pernocta/templates/ports.toml
[[port]]
id = "P-T00000A1"
element = "E-T000000A"
name = "to_v"
direction = "produces"
kinds = { must = ["data", "trigger"] }
type = { may = "messaging.request" }
affected_by.data = [
  "P-T00000A2",
  "unmodelled",
]
# …and its input P-T00000A2, V's two ports, and the connections C-T0000AB1 (u → v)
# and C-T0000BA1 (v → u)

# pernocta/model/elements.toml
[[element]]
id = "E-A0000000"
kinds = { exact = ["c4.component"] }
name = "a"
parents = ["E-W0000000", "E-X0000000", "E-Z0000000"]
templates = [
  { of = "custom:E-T000000A", root = "E-X0000000" },
  { of = "custom:E-T000000B", root = "E-Z0000000" },
]

[[element]]
id = "E-X0000000"
name = "a_b"
parents = ["E-W0000000"]
templates = [
  { of = "custom:E-T0000000" },
]
# …B images V in X and U in Y; C images V in Y and U in Z; Y and Z are like X

# pernocta/model/ports.toml
[[port]]
id = "P-A00000X1"
element = "E-A0000000"
name = "to_b"
direction = "produces"
kinds = { exact = ["data", "trigger"] }
type = { exact = "custom.peer_request" }
templates = [
  { of = "custom:P-T00000A1", root = "E-X0000000" },
]
```

## Consequences

- **record-format revisions 7 and 8:**
  - revision 7, the parts that don't concern templates: elements' `parents` and `kinds`
    replace `parent` and `kind`, and ports are exposed across several parents (§4, §7)
  - revision 8: `templates` on every record type in the model, template contexts (§1), and
    protocols removed (§8), along with protocol values
- **Findings:**
  - G2 and G3 and the message part of D7 are replaced by mapping findings (§2) and
    conformance findings (§3–§6)
  - the codes are M1–M3 for the mapping and G5–G8 for conformance (record-format §6)
- **Building blocks become templates.** A kind names what something is; a template gives
  its parts, ports and invariants. MVC's "the model doesn't depend on the view" is an
  invariant in the MVC template.
- **A template that lists its kinds in `may` is closed to kinds defined later,** including
  more specific ones. That is intended, since a new kind adds meaning; a template that
  should accept them says `must` instead (§4).
- **Instances add elements:** one per protocol use. pernocta writes an instance in one step,
  either with `templates` entries (a standard to conform to) or without (a starting point
  that keeps no link), and views hide instance roots by default. Whether this stays cheap
  enough (P12) is to be measured on the example project and quakelog.
- **Specs to revise:**
  - structure-format §2–§3 and §6
  - types.md T-3
  - partial-knowledge's rules for protocols on ports
  - record-format §3
- **Code and fixtures to change:** model, store specs, the registry (no protocol sort;
  template contexts), derived exposure, the example project (its protocols become pack and
  project templates, with instance elements), test packs, spec snippets and schemas.
- **The slice 1 plan changes** (core-architecture §6). Revision 6 stays done as part of 4c,
  and its protocol-based flow checks are dropped. Then:
  - 4d is revisions 7 and 8: the format, the model and derived structure
  - 4e is the conformance checks, and the flow check that remains (a connection's type
    within its producing port's, and graded against its consuming port's)
  - 4f is invariants, and 4g wiring and tests
