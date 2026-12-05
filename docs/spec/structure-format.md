# Structure model: elements, ports, templates and connections

> **Status: the abstract model, revised to the ADRs (2026-10-22).** This document explains
> the structure layer: what elements, ports, connections, templates, kinds and invariants
> are, and why. The decisions it rests on are listed in §0 and recorded as ADRs; the
> concrete file format is [record-format.md](record-format.md); payload types are
> [types.md](types.md), and the set semantics [partial-knowledge.md](partial-knowledge.md).
> Where this document and an ADR differ, the ADR holds.
>
> The snippets here are pernocta TOML records in canonical form, one `# model/<file>` or
> `# templates/<file>` comment per file they belong in; `tests/test_spec_snippets.py` checks that they load.
> §11 describes the LikeC4 syntax of the first draft, kept only as history
> ([ADR 0002](../decisions/0002-structure-format.md)); the LikeC4 example workspace in
> [`examples/structure-profile/`](examples/structure-profile/) was checked with
> `likec4 validate` (v1.59.4) when it was written.

## 0. Decisions so far

| # | Decision | Source |
|---|---|---|
| D-1 | The structure layer is formal. Natural language lives in the requirements layer. | Review, 2026-10-12 |
| D-2 | Prose in structure is non-authoritative `notes` metadata, and is **left out of MVP builds entirely**. *(Amended by [ADR 0033](../decisions/0033-descriptions.md): elements, ports, connections, views, types and invariants have a non-authoritative `description`. `notes` stay out.)* | Review, 2026-10-13 |
| D-3 | `forbids` gets both scopes, direct and transitive. **Transitive has priority.** Neither is an MVP feature. | Review, 2026-10-13 |
| D-4 | *(Superseded by D-21: protocols became templates, which are pernocta records.)* Protocol definitions live in pernocta, not in LikeC4. They are imported from standard formats (OpenAPI and others) by translators into one canonical format (§3.5). | Review, 2026-10-13 |
| D-5 | Lifecycle statuses (planned, development, maintenance, deprecated), permissions and write policies are **out of MVP scope**. Policies will later be customisable per system and per user. | Review, 2026-10-13 |
| D-6 | Requirements stay Markdown. Structure links to them by reference, and requirements carry reverse links to the elements that implement them (§10). | Review, 2026-10-13 |
| D-7 | The first-class frontend is a local web app served by the core. See [ADR 0007](../decisions/0007-browser-first-frontend.md). | Review, 2026-10-13 |
| D-8 | **Ports are never implicit.** An element can present a most general port that supports any connection. It is the default when two elements are connected without enough information. | Review, 2026-10-13 |
| D-9 | **Declarations denote sets.** Creating an element, port or connection chooses a set of allowed members; the model is legitimate while some member satisfies every constraint; defaults are non-restrictive. Semantics proposed in [partial-knowledge.md](partial-knowledge.md). | Review, 2026-10-13 |
| D-10 | Importing existing codebases is deprioritised. pernocta is designed against projects built forward from scratch first (portfolio: quakelog). | Review, 2026-10-13 |
| D-11 | **No shorthand; structure files are written by pernocta**, in one canonical, fully explicit form ([ADR 0010](../decisions/0010-tool-written-model-files.md)). | Review, 2026-10-13 |
| D-12 | **The core knows no language, data format, protocol, type-source format or version scheme.** HTTP, JSON, Python and the rest come from packs ([ADR 0009](../decisions/0009-core-is-format-agnostic.md), [ADR 0014](../decisions/0014-packs.md)). Every protocol ID in this document comes from a pack, not the core. | Review, 2026-10-13 |
| D-13 | **Version ranges are sets** (on languages, protocols and external APIs), handled by the general set semantics (FOUNDING P14, [ADR 0008](../decisions/0008-declarations-denote-sets.md); partial-knowledge.md §3.2). | Review, 2026-10-13 |
| D-14 | **Source of truth: files plus a disposable SQLite working store** ([ADR 0001](../decisions/0001-source-of-truth.md)); **format: pernocta's own TOML records, flat and ID-referenced, one file per record type; LikeC4 dropped** ([ADR 0002](../decisions/0002-structure-format.md)). | Review, 2026-10-13 |
| D-15 | **IDs:** `E-` element, `P-` port, `C-` connection, `R-` requirement, `V-` view, plus 8 Crockford base32 characters ([ADR 0003](../decisions/0003-ids.md)). **Bindings:** `path:<glob>` or `<domain>:<canonical symbol>` (a pack domain with the `binding` capability), made by selecting a definition; SCIP deferred ([ADR 0004](../decisions/0004-bindings.md)). The 4-character IDs, `L-` prefixes and `symbol:` bindings in this document are historical. | Review, 2026-10-13 |
| D-16 | *(Partly superseded by D-20: `carries` became the connection's own `type`.)* **Dependencies are ports and connections** under import, link or include protocols; there is no `depends_on`. **Connections carry types** (what actually crosses), within the protocol's message types; ports say what they *can* send or accept. **Every protocol message has a type**, often abstract. **A port has one job.** **Names are snake_case**, unique among siblings. **JSON payload types are JSON Schemas.** Details: [types.md](types.md). This supersedes `depends-on` and the relation-kind tables in §7 where they conflict. | Review, 2026-10-14 |
| D-17 | *(Superseded by D-18.)* **Three core connection kinds**, `triggers`, `depends` and `abstracts`, as effects in the type system with permission semantics. Each has an **isolation** constraint over paths (A does not cause B, B is independent of A, B does not derive from A). **Ports are one-way.** Everything else is in topic plugins ([ADR 0012](../decisions/0012-core-connection-kinds.md)). Supersedes the `data` family of §7.1 and the three graphs of §4.4 | Review, 2026-10-15 |
| D-18 | *(Partly superseded by D-19.)* **Connection kinds are a field** (`trigger`, `data`, `unknown`); `abstracts` dropped. **Ports are one-way and single-typed**, and an output port's `affected_by` lists the inputs that may affect it, defaulting to all inputs plus `unmodelled`. **Parents wrap their children:** their ports are derived from children's external connections, they may own ports during top-down modelling, and they don't bind to code. **Isolation** in two forms is a record and is checked in slice 1 ([ADR 0013](../decisions/0013-ports-parents-isolation.md)) | Review, 2026-10-16 |
| D-19 | **Kinds are sets, each a graph; kinds form one restricted type system** (hierarchies with `refines` and `includes`); `affected_by` has a list per kind; isolation is one shape of **invariant** ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md)) | Review, 2026-10-21 |
| D-20 | *(Partly superseded by D-21: templates replace protocols.)* **Connections describe themselves; protocols constrain them.** A connection holds its own kinds and payload `type`, and, if it names a protocol, the one `message` it implements. A protocol lists `roles` and `messages` by name and constrains them with `role.<r>` and `message.<m>` tables. Outcomes are values of a message's type, not separate messages ([ADR 0016](../decisions/0016-connections-describe-themselves.md)) | Review, 2026-10-22 |
| D-21 | *(Partly superseded by D-22: containment is a tree, and instances are records.)* **Templates replace protocols; parents may overlap.** A template is ordinary structure in a template context (a pack's `templates/`, or the project's): an element with its descendants, ports, connections and invariants. Records follow it through `templates = [{ of, root }]`, and conform when each of their intervals lies within the template's. An element may have several parents, so the same template can be instantiated around any group of elements. Element kinds are intervals ([ADR 0017](../decisions/0017-templates.md)) | Review, 2026-10-22 |
| D-22 | **Containment is a tree; instances are records.** An element has one `parent`. A template is a directory of its context with no root, and an instance is a `T-` record that images name through `templates = [{ of, instance }]`. Views are exported to LikeC4 and Mermaid and keep no positions ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md), [ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md)) | Review, 2026-10-30 |

## 1. Purpose and layering

| Layer | Form | Natural language |
|---|---|---|
| Requirements (intent) | Markdown + front matter | **Allowed.** This is where everything not yet formalised lives. |
| **Structure** | pernocta TOML records ([record-format.md](record-format.md)) | **None** in MVP. Later only as `notes`, never authoritative. |
| Code | Source files | n/a |

- **SF1. Structure is formal.** An element or connection means only what its kind, its typed
  attributes and its references say. Names and titles are labels, not semantics.
- **SF2. Anything that can't be formalised goes in a requirement**, linked with `satisfies`.
  A connection nobody has formalised yet is still recorded, with nothing but its ports:
  every check on it is then a possible mismatch until it is given kinds and a type.
- **SF3. Never shoehorn.** Every declaration is a set, and saying less means a larger set
  ([partial-knowledge.md](partial-knowledge.md)). Code that fits no specific building
  block is a `unit` with general ports, or is left unmapped (P9). The checker verifies
  what is declared; it never demands more of a record's fields. The list of records is
  closed (P14): a connection crossing between two siblings' subtrees needs a summary
  connection between the siblings, and is a finding without one
  ([ADR 0039](../decisions/0039-apis-as-types.md) §1, G11).
- **SF4. Kinds are language-neutral** (P10).

## 2. Core concepts and how their types fit together

### 2.1 The concepts

| Concept | What it is | Where it lives |
|---|---|---|
| **Element** | A thing in the system: a component, store, thread, person, chip. Parents wrap their children ([ADR 0013](../decisions/0013-ports-parents-isolation.md)), and each element has one parent or none: containment is a tree ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md)) | `element` record |
| **Port** | A named endpoint on an element, one-way and single-typed: it produces or consumes, with kinds and a type (§2.3) | `port` record |
| **Connection** | An edge from a producing port to a consuming one, with its own kinds and payload type ([ADR 0016](../decisions/0016-connections-describe-themselves.md)) | `connection` record |
| **Kind** | A name in a hierarchy, for elements or for connections. A connection kind is a graph: `trigger`, `data`, `requires` ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md)), and kinds from packs ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md)) | `kind` records, from packs and `kinds.toml` |
| **Template** | Structure that other structure follows: an element with its parts, their ports, connections and invariants. A protocol, a building block or a pattern (§3) | Records in a template context: a pack's `templates/`, or `pernocta/templates/` |
| **Type source** | A file whose definitions types refer to: OpenAPI, `.proto`, a header, an X-macro manifest, a register map, a JSON Schema ([types.md §5](types.md#5-type-sources)) | A file in the repository, referenced from type expressions |
| **Invariant** | A property of paths in one kind's graph: no path, or no cycle (§7.3) | `invariant` record |

### 2.2 Who declares compatibility: elements, protocols, or both?

This is a well-known question in architecture description languages, and they settle on
the same answer: **both, meeting at a third concept.** Elements declare what they offer
(ports); protocols declare what each role needs; a connection is legal when each attached
port matches the role it fills.

| Language | Element side | Connector side | Where they meet |
|---|---|---|---|
| ACME / Wright | component **ports** | connector **roles** | an *attachment* binds port to role; compatibility is a protocol-refinement check |
| SysML v2 | **ports** typed by port definitions | **interface / connection definitions** with typed ends | a connection between compatible ports |
| AADL | component **features** (data, event, access ports) | **connections** | legality rules by component category |
| Programming languages | a function's parameter types | the type a call site expects | type checking at the call site |

pernocta's third concept is the **template** ([ADR 0017](../decisions/0017-templates.md)).
A protocol, a building block or a pattern is written as the structure it describes: an element for the whole, an element
for each role, the ports and connections between them, and invariants over them. Things
that follow it are its images:

- **The roles are the template's elements.** An element playing a role is an image of
  one, and its kinds must lie within that element's kinds: category legality, as in AADL.
  A shared-state template can require its server to be a store.
- **The messages are the template's connections.** A connection between two images is an
  image of one, and its kinds and type must lie within the template connection's.
- **A connection needn't follow a template at all.** Then it is a custom connection, with
  its own kinds and type and nothing to conform to ([ADR 0016](../decisions/0016-connections-describe-themselves.md)).
- **A building block is a template too.** A mutex is a resource with a lock port; a queue
  has a `sink` and a `source`; MVC is three parts and an invariant (§6).

### 2.3 Ports (named endpoints)

A port says *which* interface of an element a connection uses. It matters when one
element takes part in several exchanges, or in the same kind of exchange several times. Here the
orders API takes orders on `public` and administration on `admin`, both HTTP, and calls
billing over gRPC. Each port's type points into its type source (types.md §5), and
`billing` says that only public orders lead to charges:

```toml
# model/elements.toml
[[element]]
id = "E-G1WEB7RQ"
kinds = { exact = ["c4.component"] }
name = "web"

[[element]]
id = "E-G2APQ4TM"
kinds = { exact = ["c4.component"] }
name = "orders_api"

# model/ports.toml
[[port]]
id = "P-G1QRD5XN"
element = "E-G1WEB7RQ"
name = "orders"
direction = "produces"
kinds = { exact = ["data", "trigger"] }

[[port]]
id = "P-G3PBC8KD"
element = "E-G2APQ4TM"
name = "public"
direction = "consumes"
kinds = { exact = ["data", "trigger"] }
type = { exact = "openapi:@api/public.yaml#/components/schemas/OrderRequest" }

[[port]]
id = "P-G4ADM2VF"
element = "E-G2APQ4TM"
name = "admin"
direction = "consumes"
kinds = { exact = ["data", "trigger"] }
type = { exact = "openapi:@api/admin.yaml#/components/schemas/AdminRequest" }

[[port]]
id = "P-G5BXG9RW"
element = "E-G2APQ4TM"
name = "billing"
direction = "produces"
kinds = { exact = ["data", "trigger"] }
type = { exact = "protobuf:@proto/billing.proto#billing.ChargeRequest" }
affected_by.data = [
  "P-G3PBC8KD",
]
affected_by.trigger = [
  "P-G3PBC8KD",
]

# model/connections.toml
[[connection]]
id = "C-G1WPH3ZT"
from = "P-G1QRD5XN"
to = "P-G3PBC8KD"
kinds = { exact = ["data", "trigger"] }
```

Without ports, a connection from `web` to `orders_api` can't say whether the public or the
admin API is meant. With them, the checker can verify that the connection's kinds and type
agree with both ports', and that `public` is bound to code serving `api/public.yaml`. That
the exchanges are HTTP and gRPC would come from templates in those packs (§3), which the
ports and connections would follow.
Ports are one-way ([ADR 0013](../decisions/0013-ports-parents-isolation.md)), so the HTTP
responses travel on data ports in the other direction; they are left out here.

**Ports are always explicit (D-8).** Every connection attaches to a port at each end. The
*most general port* (nothing declared: any kinds or payload possible) is
the default when a user
connects two elements without saying more, and each such connection gets its own fresh
general port at each end (partial-knowledge.md, PT1–PT4). Binding an element to code
narrows its ports to the real interface, which in turn constrains the connections they
can take part in. Views can still hide ports: a parent shows exactly the connections
that leave it (record-format §3.9).

Examples A–H in the workspace still connect elements directly, from before D-8 and D-11.
They must be rewritten with explicit ports once pernocta's writer exists, and are kept for
now only to illustrate connection kinds.

## 3. Templates

### 3.1 A template is structure

A protocol is a small piece of structure: roles that exchange messages in some order. A
building block is too: a queue is a sink and a source; MVC is three parts that may not
depend on each other in certain ways. pernocta writes each as **the structure itself**
([ADR 0017](../decisions/0017-templates.md)): ordinary element, port, connection and invariant records, in a template context
of their own (record-format §3.5).

| A protocol's | is, in a template |
|---|---|
| name | the template: a directory of its context, `templates/<name>/` ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md)) |
| roles | the template's top-level elements, its participants, with the `kinds` the elements playing them must have |
| messages | connections between the participants' ports, with the `kinds` and `type` each implementing connection must lie within (a request is `data` and `trigger`; its type is often abstract, [types.md](types.md)) |
| what one side's output depends on | `affected_by` on the template's ports |
| what may never happen | invariants over the template's elements and ports |
| the order of messages | deferred: a sequence over the template's connections |

Templates come from packs (a `python` pack's call, an `http` pack's exchange) or from the
project. Calling conventions (static or dynamic typing, fixed or variadic arity) and media
(in-process, network, bus) are the business of the packs that define them, through the
kinds and types of their templates. What one protocol carries over another (TCP over IP)
is said by connections' types.

### 3.2 Instances

A group of records follows a template by being its **instance**: an `instance` record
naming the template, and an image of each template record. Every image names the template
record it follows and the instance, so the mapping is explicit and checked record by
record (record-format §3.5). An instance is not an element, and wraps nothing
([ADR 0026](../decisions/0026-tree-model-and-instance-records.md)).

- **Containment stays a tree.** The images of a template's participants stay wherever they
  are in the model. When A, B and C each talk to the other two, three instance records name
  the three pairs, and A, B and C keep their one parent each.
- **An image conforms** when each of its intervals lies within its template's: its kinds
  and type, an output's `affected_by`, an invariant's strength. An element may follow
  several templates (a client in a client-server exchange that is also a browser), and
  conforms to each.
- **Extras are allowed:** an instance may have more parts, ports and connections than its
  template. A missing image is a warning, since an instance may be incomplete (P9).
- **Using a template** writes the instance record and an image of each template record,
  with `templates` entries to conform to it, or a copy without them as a starting point.

**One connection, one message.** Ports are one-way, so a request and its reply are two
connections, each an image of its own template connection ([ADR 0013](../decisions/0013-ports-parents-isolation.md), [ADR 0016](../decisions/0016-connections-describe-themselves.md)). A reply that
can succeed, refuse or fail is one connection whose type includes all three outcomes, not
three connections. Which reply answers which request isn't recorded in v1.

### 3.3 Two roles or more

A connection has exactly two ends: a producing port and a consuming one. A template with
three or more roles is no different: each flow is one connection. Here a checkout asks a
fraud scorer for a score, and the score goes to a separate listener. The project's
template `request_reply` has three roles, and one instance record ties the three
participants to it:

```toml
# templates/request_reply/elements.toml
[[element]]
id = "E-H5RRT001"
name = "requester"

[[element]]
id = "E-H5RRT002"
name = "responder"

[[element]]
id = "E-H5RRT003"
name = "reply_consumer"

# templates/request_reply/ports.toml
[[port]]
id = "P-H5RRT001"
element = "E-H5RRT001"
name = "request"
direction = "produces"
kinds = { must = ["data", "trigger"] }

[[port]]
id = "P-H5RRT002"
element = "E-H5RRT002"
name = "request"
direction = "consumes"
kinds = { must = ["data", "trigger"] }

[[port]]
id = "P-H5RRT003"
element = "E-H5RRT002"
name = "reply"
direction = "produces"
kinds = { must = ["data"] }
affected_by.data = [
  "P-H5RRT002",
  "unmodelled",
]

[[port]]
id = "P-H5RRT004"
element = "E-H5RRT003"
name = "reply"
direction = "consumes"
kinds = { must = ["data"] }

# templates/request_reply/connections.toml
[[connection]]
id = "C-H5RRT001"
from = "P-H5RRT001"
to = "P-H5RRT002"
kinds = { must = ["data", "trigger"] }

[[connection]]
id = "C-H5RRT002"
from = "P-H5RRT003"
to = "P-H5RRT004"
kinds = { must = ["data"] }

# model/elements.toml
[[element]]
id = "E-H1CHK6MA"
kinds = { exact = ["c4.component"] }
name = "checkout"
templates = [
  { of = "custom:E-H5RRT001", instance = "T-H4SCRNG0" },
]

[[element]]
id = "E-H2FRD3QS"
kinds = { exact = ["c4.component"] }
name = "fraud_scorer"
templates = [
  { of = "custom:E-H5RRT002", instance = "T-H4SCRNG0" },
]

[[element]]
id = "E-H3SC0RE5"
kinds = { exact = ["c4.component"] }
name = "score_listener"
templates = [
  { of = "custom:E-H5RRT003", instance = "T-H4SCRNG0" },
]

# model/instances.toml
[[instance]]
id = "T-H4SCRNG0"
template = "custom:request_reply"

# model/ports.toml
[[port]]
id = "P-H1REQ7NB"
element = "E-H1CHK6MA"
name = "score_requests"
direction = "produces"
kinds = { exact = ["data", "trigger"] }
type = { exact = "avro:@schemas/score.avsc#ScoreRequest" }
templates = [
  { of = "custom:P-H5RRT001", instance = "T-H4SCRNG0" },
]

[[port]]
id = "P-H2REQ4KT"
element = "E-H2FRD3QS"
name = "requests"
direction = "consumes"
kinds = { exact = ["data", "trigger"] }
templates = [
  { of = "custom:P-H5RRT002", instance = "T-H4SCRNG0" },
]

[[port]]
id = "P-H2SCR9WD"
element = "E-H2FRD3QS"
name = "scores"
direction = "produces"
kinds = { exact = ["data"] }
type = { exact = "avro:@schemas/score.avsc#Score" }
templates = [
  { of = "custom:P-H5RRT003", instance = "T-H4SCRNG0" },
]
affected_by.data = [
  "P-H2REQ4KT",
]

[[port]]
id = "P-H3SCR2MG"
element = "E-H3SC0RE5"
name = "scores"
direction = "consumes"
kinds = { exact = ["data"] }
templates = [
  { of = "custom:P-H5RRT004", instance = "T-H4SCRNG0" },
]

# model/connections.toml
[[connection]]
id = "C-H1REQ8JX"
from = "P-H1REQ7NB"
to = "P-H2REQ4KT"
kinds = { exact = ["data", "trigger"] }
templates = [
  { of = "custom:C-H5RRT001", instance = "T-H4SCRNG0" },
]

[[connection]]
id = "C-H2SCR5PV"
from = "P-H2SCR9WD"
to = "P-H3SCR2MG"
kinds = { exact = ["data"] }
templates = [
  { of = "custom:C-H5RRT002", instance = "T-H4SCRNG0" },
]
```

The instance record says that the two connections belong to one exchange, which the first
draft needed a separate connector element for. Pub/sub topics, buses
with many devices, and the composite building blocks (§6) use the same mechanism.

### 3.4 Calling conventions, standard protocols and custom connections

| Situation | Structure: a template from | Types: from |
|---|---|---|
| C ABI on x86-64 Linux | a C pack's call | a header |
| wasm host import (mtbf) | a wasm pack's host import | an X-macro manifest |
| Python call, needing positional-only parameters | a Python pack's call; the element's `language_version` says which Pythons | the function's own signature |
| HTTP API | an HTTP pack's exchange | OpenAPI |
| gRPC | a gRPC pack's call | `.proto` |
| SQL | a SQL pack's client and server | DDL |
| I²C | an I²C pack's bus | a register map |
| Project-defined | the project's `templates/` | as its records say |
| A connection no template describes | none: a custom connection | its own `type` |

### 3.5 Representation: templates and type sources

Templates are pernocta records, from packs or the project. Their messages' shapes are
types, and types refer into type sources: OpenAPI, `.proto`, JSON Schema, SQL DDL, C
headers ([ADR 0011](../decisions/0011-type-sources.md)). So the formats that describe shapes
are read as they are, by the packs whose domains understand them, and no format is
translated wholesale into another.

What templates add is what those formats lack: roles as elements, message kinds, what
depends on what, and invariants. A pack may later translate a standard's operations into
templates, for example an AsyncAPI document's operations into connections. The formats
worth reading that way:

| Format | Covers well | Lacks |
|---|---|---|
| **AsyncAPI 3** | Messages, send/receive operations, request/reply, transport bindings (HTTP, WebSocket, Kafka, AMQP, MQTT, …) | In-process calls and ABIs; ordering beyond reply |
| **Smithy**, **TypeSpec** | Protocol-agnostic operations and shapes; emitters to OpenAPI, JSON Schema, protobuf | Roles beyond client/server; message ordering |
| **WIT** (wasm component model) | Function-level interfaces and the canonical ABI, an exact fit for mtbf's host calls | Networks, buses |
| **Scribble** (multiparty session types) | Roles and ordering, formally, with projection to each role | Data shapes, transports |

## 4. Graphs

### 4.1 Where the graphs come from

The first draft's three graphs came from two established splits:

1. **Static versus runtime structure.** Architecture documentation separates the *module*
   view (code units and their uses, imports and inheritance) from the
   *component-and-connector* view (running instances and how they interact), and from
   the *allocation* view (what runs where). This is the SEI's "Views and Beyond"
   viewtypes; Kruchten's 4+1 model makes a similar split.
2. **Control versus data.** Program analysis separates control flow (call graphs: what
   can cause what to execute) from data flow (def-use chains, taint: where values can go).

mtbf showed both splits matter in practice. R-0A5B (layering) is a rule about
*linking*: static. R-E1FS (authoring reaches runtime only via the vault) is a rule about
*data*: runtime.

### 4.2 What "depends on" means

**A depends on B** when A can't be built, linked, loaded, tested or developed unless B is
present. It holds even if the code never runs. It is modelled as a `requires` connection
from the dependant to the provider ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md)
§3), at the level of detail that matters for the system; a pack may refine the kind where
the mechanism matters. What an import carries, the names it imports, may be modelled too,
as a `data` connection from the provider whose type is those names (record-format §4).
Dependencies in code (imports, `#include`s, link lines, package manifests) are also
*extracted*, lifted to the elements that own them, and checked against the declared ones
(D2, D3).

The dependency graph and the interaction graphs answer different questions, and differ
in practice:

- **Interaction without dependency.** mtbf's `geo.zig` *calls* `hostapi_geometry` on every
  run, but compiles with no build dependency on it: the wasm imports are resolved by name
  at load time. Both sides depend on a shared type source (the `.def`), not on each other.
- **Dependency without interaction.** mtbf's engine links `compiler.cpp` but only reads a
  version string from it.
- **Opposite directions.** With a callback, A depends on B (to register itself), and B
  later calls A.

They also have different nodes. Dependencies hold between *code units*, interactions
between *running instances*. One worker module running as four threads is one node in
the dependency graph and four participants at runtime. Like C4, this profile lets one
element stand for both, and would count the running copies with an attribute of an
execution context (`replicas`), once contexts exist (§8). That is not *multiplicity*,
which counts a template record's images in one instance (glossary). A stricter split is
open question 3.

### 4.3 Is starting an interaction just moving data?

Not necessarily, and the model doesn't assume it. Starting an interaction sends the first
message, so an initiating connection usually carries data too; but a pure signal carries
none (its type is `nothing`), and whether every trigger also counts as information is a
modelling choice. So `trigger` and `data` are independent kinds, and a project that wants
every trigger to be data says so as a convention (`[conventions.kinds]`, [ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §7). The
same holds for waiting, which a pack defines as a kind of its own.

### 4.4 Kind graphs

Every connection kind is a graph ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §3): a connection is an edge of each kind it has,
and of every kind those refine. Paths continue through an element only along its
`affected_by.<kind>` lists, from an input to an output.

| Graph | Edge a → b when | Answers |
|---|---|---|
| `data` (information flow) | a connection of kind `data` goes from a to b | Can information from a reach b? (confidentiality, provenance, the R-E1FS kind of rule) |
| `trigger` (initiation) | a connection of kind `trigger` goes from a to b | Who causes work to happen? (failure and load propagation, polling versus push) |
| a waiting kind, from a pack | a connection a waits for goes from b to a | Who blocks on whom? (deadlock, latency, real-time rules such as "an interrupt handler never waits") |
| `requires` (static dependency) | a needs b to be built, loaded or run | What must exist for a to be built, loaded or run? Which parts may depend on which? |

Graphs are related by what one connection is: a call's request is `data` and `trigger`; its
reply is `data`, and, where the caller blocks for it, a waiting kind too. Containment
(elements' `parent`, a tree: [ADR 0026](../decisions/0026-tree-model-and-instance-records.md)) is
a separate hierarchy, and allocation (what runs where) awaits a kind of its own.

Pull and push show why initiation and data direction differ. A reader *pulling* from a
store triggers the store (reader → store) while the data flows back (store → reader). A
producer *pushing* to a consumer does both in the same direction.

**How the graphs interact.** Rules can relate them. For example, when two elements exchange
data whose type is defined in a type source, each side's bound code should conform to
that definition. A side that holds its own hand-written copy (mtbf's Zig externs) is
simply a second type source, and a mismatch is a graded finding (types.md §4).

**Phases.** Each connection also has a phase (build, load, run). The authoring/runtime split
is a statement about which phases may carry which edges.

## 5. Element kinds

The core defines one element kind, `unit`: anything identifiable, the least stringent
kind, which every kind refines. Every other kind comes from a pack, or from the project's
`kinds.toml`, with `refines` and `includes` ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §1). For example, a `c4` pack after
the C4 model, and topic packs for the rest:

| Kind | What it is |
|---|---|
| `c4.person`, `c4.software_system`, `c4.container`, `c4.component`, `c4.code` | C4's people and levels: the systems and the parts they are made of |
| an external | Outside the model's control: service, library, device |
| an interface | A named set of operations, offered through ports |
| a data type | A data type, schema or class (language packs map constructs here) |
| a state machine | States, events, transitions; its definition is a type source (e.g. SCXML) |
| a store | Data at rest |
| a resource | Something finite: bus, core, pool, port number, licence seat (`capacity`) |
| a context | An execution context: process, thread, task, event loop, interrupt |

Ports are not a kind: they are records of their own (§2.3). An element's `kinds` are an
interval, like a connection's ([ADR 0017](../decisions/0017-templates.md) §4), so a template can say what its roles' elements
must be at least, and at most.

## 6. Building blocks

A building block is a pre-made, best-practice piece of structure. Following P11, each is
defined by: what it is; its parts and roles; required attributes; invariants; implied
connections and constraints; a verification method; and optionally an external tool.
Building blocks come from packs ([ADR 0014](../decisions/0014-packs.md)), as two kinds of
record: a `kind` names what something is, with its refinements and attribute declarations
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md)); a template gives its parts, ports, connections and invariants ([ADR 0017](../decisions/0017-templates.md)).
Verification that data can't express will be pack code, once it has a declaring record.

| Level | Examples |
|---|---|
| Architectural | `mvc`, `layered`, `pipeline`, `pub_sub`, `client_server`, `plugin_host`, `bridge`, `repository`, `facade` |
| Behavioural | `state_machine`, `actor` (mailbox), `observer`, `command`, `circuit_breaker` |
| Concurrency / resource | `mutex`, `semaphore`, `rw_lock`, `queue`, `pool`, `rate_limiter`, `scheduler`, `lease` |

- **Composite blocks are instances** of their templates, like any protocol (§3.2).
- **Patterns carry invariants.** The `mvc` template's model doesn't depend on its view: a
  `no_path` invariant over `requires`, copied into every instance.
- **Never forced (SF3).** Re-kinding upwards towards `unit` is always allowed. Re-kinding
  downwards is checked against the block's invariants.

## 7. Connection kinds and templates

Every connection has a set of **kinds**, each of which is a graph it belongs to
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §3), and may follow a **template** that says how it works (§3). The core defines
the kinds `trigger`, `data` and `requires` and no templates; packs define further kinds, and templates
of their own (a Python call, an HTTP exchange, an SQL session), each pack organised around
one idea.

### 7.1 Exchanges a topic pack might define

For example, a messaging pack could define templates for these exchanges:

| Exchange | Typical sequence of its connections |
|---|---|
| `call` | call · (return \| raise) |
| `message` | message (one-way) |
| `stream` | open · data* · close |
| `shared_state` | read: query · rows; write: write · ack |
| `signal` | event (no payload) |

A connection following one of these is an image of one of its connections, carries its own
`type`, and may have `phase` and attributes (timing: `timeout_ms`, `period_ms`,
`deadline_ms`).

### 7.2 Dependencies

Imports, links, includes, and build, test or development requirements are `requires`
connections from the dependant to the provider ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md)
§3), of kinds packs may refine; a topic pack for build and development dependencies
defines their templates. What an import carries may also be a `data` connection from the
provider, typed by the names it imports, as the example project's pydantic import is
(record-format §4). The other structural uses first listed beside the old `depends-on` (`owns`,
`allocated_to`, `specializes`, `instantiates`, `produces`, `derives_from`, `replaces`) are
connection kinds, defined in a pack when each is first needed.

Exchanges with three or more roles are templates with three or more children (§3.3).

### 7.3 Constraints (not MVP, D-3)

Since [ADR 0015](../decisions/0015-kinds-graphs-invariants.md), `forbids` with transitive scope is an **invariant** of shape
`no_path`, and `only-via` is `no_path` with `unless_through` (record-format §3.8), checked
in slice 1; the rest of this section stays deferred.

These add no graph edges and are drawn only in rules views. Each names the graph it
constrains and the `rule` (requirement) it formalises.

**`forbids(A, B; graph g, scope s, direction d)`.** A violation exists iff some
`a ∈ desc*(A)` and `b ∈ desc*(B)` have:

- `s = transitive` (**priority**): a path `a ⇝ b` in g. This constrains the shape of the
  whole relationship between the two subsystems, including paths through intermediaries.
- `s = direct`: an edge `a → b` in g.
- With `d = both`, the same holds with A and B swapped.

Here `g` is a connection kind, and A and B must be disjoint subtrees.

**`only-via(A, B; graph g, via V)`.** Every g-path from `desc*(A)` to `desc*(B)` passes
through `desc*(V)`. `forbids` with transitive scope is the case where no path is allowed.

**`ordered-before(A, B; what)`.** Temporal order: `init`, `shutdown`, `acquire` (a cycle
means a potential deadlock), `phase`.

Example F formalises R-E1FS: authoring and runtime are separate subsystems, joined only
by the vault. Authoring packs assets into the vault at build time, and the runtime reads
them at run time:

```toml
# model/elements.toml
[[element]]
id = "E-F1ATH5KN"
kinds = { exact = ["c4.software_system"] }
name = "authoring"
phases = [
  "build",
]

[[element]]
id = "E-F2RTM8QW"
kinds = { exact = ["c4.software_system"] }
name = "runtime"
phases = [
  "run",
]

[[element]]
id = "E-F3VAT4PJ"
kinds = { exact = ["c4.container"] }
name = "vault"

# model/ports.toml
[[port]]
id = "P-F1PCK6RS"
element = "E-F1ATH5KN"
name = "packed"
direction = "produces"
kinds = { exact = ["data"] }

[[port]]
id = "P-F2AST9GH"
element = "E-F2RTM8QW"
name = "assets"
direction = "consumes"
kinds = { exact = ["data"] }

[[port]]
id = "P-F3AST7TB"
element = "E-F3VAT4PJ"
name = "assets"
direction = "produces"
kinds = { exact = ["data"] }
affected_by.data = [
  "P-F3PCK2NV",
]

[[port]]
id = "P-F3PCK2NV"
element = "E-F3VAT4PJ"
name = "packed"
direction = "consumes"
kinds = { exact = ["data"] }

# model/connections.toml
[[connection]]
id = "C-F1PCK3WM"
from = "P-F1PCK6RS"
to = "P-F3PCK2NV"
kinds = { exact = ["data"] }
phase = "build"

[[connection]]
id = "C-F2AST6KD"
from = "P-F3AST7TB"
to = "P-F2AST9GH"
kinds = { exact = ["data"] }
phase = "run"

# model/invariants.toml
[[invariant]]
id = "I-F1DTA5RX"
kind = "data"
shape = "no_path"
from = [
  "E-F2RTM8QW",
]
to = [
  "E-F1ATH5KN",
]
satisfies = [
  "R-E1FSWQ8B",
]

[[invariant]]
id = "I-F2TRG8MZ"
kind = "trigger"
shape = "no_path"
from = [
  "E-F1ATH5KN",
]
to = [
  "E-F2RTM8QW",
]
satisfies = [
  "R-E1FSWQ8B",
]

[[invariant]]
id = "I-F3VXA2QD"
kind = "data"
shape = "no_path"
from = [
  "E-F1ATH5KN",
]
to = [
  "E-F2RTM8QW",
]
unless_through = [
  "E-F3VAT4PJ",
]
satisfies = [
  "R-E1FSWQ8B",
]
```

The three invariants are what R-E1FS means as paths
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §6). Nothing in the runtime
affects authoring; authoring never causes the runtime to act; and authoring's data reaches
the runtime only through the vault, which is `only-via` written as `no_path` with
`unless_through`. A `forbids` with direct scope, about single edges rather than paths, has
no record yet.

## 8. Concurrency and shared resources (not scheduled)

The split from draft 0 stands:

- **The shared element** holds `capacity`, `sharing`, `arbitration` and `overflow`.
- **The access connection** holds `access`, `priority`, `weight`, `budget`, `blocking` and
  `max_hold_us`.
- **Contexts**, through `allocated-to`, say whether two accesses can overlap at all.

Standard methods (mutex, queue, scheduler, rate limiter, pool) are building blocks that
set these attributes. Checks: unarbitrated sharing, unguarded access, lock-order cycles,
hold budgets. The "waits" check (no waiting in an interrupt context) is an invariant over
a waiting kind, and lock-order cycles a `no_cycle` invariant. See examples C and D.

## 9. Out of MVP scope (D-2, D-5)

- `notes` (prose) metadata. A one- or two-sentence `description` is in, by
  [ADR 0033](../decisions/0033-descriptions.md)
- Lifecycle statuses and their policies. P9 still holds: *planned* is derived from having
  no binding (the glossary definition), so no stored status is needed for it.
- Permissions, write policies, ownership and acceptance rules (draft 0 §9). The decision
  that a connection's owners include both endpoints' owners is kept for later.
- Constraints beyond invariants (§7.3), and the concurrency checks (§8)

## 10. Links between requirements and structure (D-6)

**Forward link, structure → requirement:**

```toml
# model/elements.toml
[[element]]
id = "E-X0ANB4QK"
kinds = { exact = ["c4.component"] }
name = "state_store"
satisfies = [
  "R-PN95TA7C#acceptance-criteria",
  "R-RSP8M3ZD",
]
```

The reference form is `<requirement-id>[#<heading-slug>]`. The ID, not the file name,
identifies the requirement (ADR 0003: renaming a file must not break links). The heading
slug follows GitHub's rules (lower case, spaces to hyphens, punctuation removed), so a
reference can target the part of a requirement an element covers.

**Reverse link, requirement → structure.** Each requirement carries a block that
**pernocta maintains**, so links are clickable in any Markdown viewer:

```markdown
<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-J4X9HQ2R](../model/elements.toml) dispatcher (c4.component)
- [E-X0ANB4QK](../model/elements.toml) state_store (c4.component), section [Acceptance criteria](#acceptance-criteria)
<!-- pernocta:end implemented-by -->
```

Rules:

- **RL1.** The forward link (`satisfies` in the structure) is the source of truth; the
  reverse block is derived from it.
- **RL2.** The format-preserving writer regenerates the block. A stale block is a finding
  (an extension of D7), never silently fixed in CI (P2).
- **RL3.** A broken heading slug is a D7 finding.
- **RL4.** Requirements are edited by hand, by people or agents. Their own references
  (front-matter `references`, and links in the body) are checked as drift: a file or
  heading that no longer exists is a D7 finding (record-format §7.4).

Storing both directions is a deliberate exception to "derive, don't duplicate". It is
there so a person or agent can navigate from a requirement without tools (P13), and RL1
keeps it from becoming a second source of truth.

## 11. LikeC4 concrete syntax (superseded by ADR 0002)

> Historical. The model is now stored as TOML records (ADR 0002). This section and the
> example workspace remain only as illustrations of the abstract model.

The profile file is
[`examples/structure-profile/profile.c4`](examples/structure-profile/profile.c4). It
declares the kinds of §5–§7 and their styles, and is shipped by pernocta, not edited per
project.

Encoding rules:

- **E1.** Metadata is the attribute store. Values are strings with a fixed lexical form
  (decimal integers, `'true'`/`'false'`, `E-`/`L-` IDs, registry names). pernocta checks
  types against schemas, because LikeC4 doesn't.
- **E2.** Every element and every relation has an `id` (`E-XXXX`, `L-XXXX`).
- **E3.** `technology` mirrors `protocol` for display only.
- **E4.** No `description` and no `notes` in MVP (D-2). Titles are labels. *(Historical:
  ADR 0033 adds `description`, which the LikeC4 exporter will write.)*
- **E5.** Views may filter by metadata (`include * where metadata.capacity is '1'`).
- **E6.** Bidirectionality is an attribute. LikeC4's `<->` exports as a single directed
  relation.
- **E7.** LikeC4 keywords can't be element names (`view` bites in MVC models).

Examples in the workspace:

| | Shows |
|---|---|
| A | wasm host call between a script and its host bridge (mtbf) |
| B | Web service: UI, HTTPS + OpenAPI, gRPC + `.proto`, SQL `accesses` |
| C | Threads, a queue, a lock-guarded cache |
| D | MCU: interrupt context, `signals` from hardware, I²C bus resource |
| E | MVC composite block with `plays-role` |
| F | Build-time vs play-time: `produces`, `accesses`, `forbids`, `only-via` |
| G | Ports: one component, three endpoints |
| H | A three-role protocol reified as a `connector` |
| I | Calculator: parser input left `basis open` (an undecided grammar) |
| J | External service whose producing port has an external `type` interval (`must` observed, `may` documented) feeding a handler that expects `int` (known mismatch) |
| K | Two most-general ports joined by a `*` connection |

## 12. Checks

The checks and their codes are listed in [record-format.md §6](record-format.md#6-loading-and-validation):
load errors; structural findings (S); broken references (D7); pack, registry and kind
findings (K); and graded findings (G), graded as in partial-knowledge §5. Invariants
(§7.3) and the flow checks of types.md §4 complete them. All are deterministic (P7).
Requirement links add RL2 and RL3 (§10).

## 13. Prior art (P4)

| Work | Relevance |
|---|---|
| AADL | Features, connections, category legality, shared-data concurrency control |
| SysML v2 | Ports, interface and connection definitions, a textual standard |
| ACME / Wright | Ports, roles, attachments; connectors as first-class types |
| Multiparty session types / Scribble | Roles and message ordering, projected to each participant |
| SEI Views and Beyond; Kruchten 4+1 | Static, runtime and allocation views (§4.1) |
| AsyncAPI, Smithy, TypeSpec, WIT | Formats packs may read or translate into templates (§3.5) |

## 14. Open questions

1. ~~Canonical protocol format~~ **Decided:** templates, with shapes in type sources (§3,
   ADR 0017). Open: which standards packs should translate into templates first.
2. **Set semantics.** See the open questions in
   [partial-knowledge.md](partial-knowledge.md#10-open-questions).
3. **Code units versus runtime instances.** One element for both (C4-style, current), or
   separate module and instance elements, so that the dependency graph and the interaction
   graphs have different node sets?
4. **Sequence notation** (deferred, ADR 0017 §8). Is a regular-expression-like sequence
   over a template's connections enough (`request · (response | error)`), or do some
   exchanges need full state machines (TCP, TLS handshakes)?
5. **Phases.** Connections and elements both have phases. Is that enough to formalise
   build-time versus run-time rules, together with invariants?
6. **Trust boundaries.** Should contexts have trust zones, and should crossings declare
   input validation (mtbf's untrusted wasm guests)?
