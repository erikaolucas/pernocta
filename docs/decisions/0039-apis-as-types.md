# ADR 0039: APIs as types, and connections between parents

**Status:** accepted (2026-12-04, project owner; proposed 2026-11-20, revised 2026-11-28,
2026-11-29 and 2026-12-04). §1's direction was agreed on 2026-11-28 (a parent's ports are
summaries, and delegation stops being a rule), 2026-11-29 (two siblings with nothing
declared between them have nothing between their subtrees, and invariants hold over
summaries) and 2026-12-04 (every crossing connection has an explicit summary, whose kinds
are the union of those under it).
§1 is implemented first, since the friction log asks for it, and before
[ADR 0037](0037-templates-for-architectures.md)'s revisions. §2 to §5 wait for a modelling
session on a repository with an HTTP API, which may revise them before they are
implemented.
**Amends, on acceptance:** FOUNDING P14, structure-format §1's SF3 and
partial-knowledge's PK2 (their scope: a record's fields; the list of records is closed).
**Amends, when implemented:** [ADR 0013](0013-ports-parents-isolation.md) §4 and its
amendment of 2026-10-16 (a parent's own port stands for its children's, and isn't waiting
to be delegated); [ADR 0015](0015-kinds-graphs-invariants.md) §3 (a summary's kinds are
a union, not one event's); [ADR 0018](0018-affected-by-lists-are-exact.md) §1 (a list on a
parent's own port is checked, not unbacked); [ADR 0034](0034-vertical-slices-cli-first.md)
§9's reason for `core.api`; record-format §3.3, §3.8, §3.9, §6 (S7 and S9 retired; G11
to G14) and §11 ("pairing a response with the request it answers" leaves the deferred
list); api.md §4.9 and cli.md (G11's proposal, and the flag that makes it); pack-api §5
(`replies`).
**Asked for by:** the project owner, 2026-11-18: a client and a server connected by an
edge whose type is an API, the client's children sending its requests and the server's
children its responses, and whether the API is then a sum of its functions; 2026-11-20:
"some kind of sense in which HTTPS messages are a type, and a particular API is a
restriction of it, i.e. a subtype"; and 2026-11-28: "making the summary-style rule the
default, and maybe removing the other rule if it's not necessary", with "in the case that
a parent port is only for a single child, it should be possible to remove the parent port
and leave it as derived, provided that the types of the ports are the same" (withdrawn on
2026-12-04, when every crossing connection came to need a summary); 2026-11-29: "an
absence of connection between parents then implies an absence of connection between
children", G11 proposing "a minimal summary connection" with the sum of the connections'
types, and "the summaries should be specific enough to abide by the invariants", and no one
creating an `any` summary; and 2026-12-04: lone connections dropped ("an additional
algorithm to implicitly create the summary connection, which would just as well be served
by an explicit record"), and no summary duplicated "to account for multiple kinds".
**Friction log:** 2026-11-17: the ports of the connection between pernocta's layers, owned
by the parents, are S7 ("not yet delegated to a child"), which reads oddly for a port
meant for every child; and coupling over the declared graph counts the parents' edge, not
the children it stands for.
**Builds on:** [ADR 0011](0011-type-sources.md), [ADR 0016](0016-connections-describe-themselves.md).

## Context

- The core knows no protocol (P10). An API document is a type source (ADR 0011), which a
  pack's domain reads. P4 names OpenAPI and protobuf among the standards to adopt.
- Ports are one-way and single-typed (types T-4), so a request and its reply are two
  connections. Which reply answers which request isn't recorded (record-format §3.3, §11).
- A port a parent owns is read as top-down modelling, waiting to be delegated to one child
  (ADR 0013 §4): S7, a port not delegated, until its `element` is changed to the child's.
  It constrains nothing inside the parent. A child's connection that crosses the parent's
  boundary is a record of its own, which the parent only exposes, so a parent's connection
  and its children's can disagree unchecked. A connection meant for all of a parent's
  children has no reading. pernocta's `operations → core` connection is one.
- One rule already reads a parent's connection as a summary: D2 (an undeclared
  dependency) accepts a `requires` connection between ancestors as covering the imports
  between their descendants.
- On 2026-11-28 the only ports owned by parents, in pernocta's own model and in the
  example project, were the two of the layer connection, both meant for every child.
  quakelog has no model yet, and mtbf's extraction predates the format.
- **The theory** (2026-11-18):
  - An API's requests form a sum: a request is one operation's, tagged with which.
  - A server is a product: one handler per operation, since a function from a sum is a
    product of functions, (A + B) → C ≅ (A → C) × (B → C). So the API isn't a sum of its
    functions. In a sum, whoever makes the value chooses the case, and here the client
    chooses.
  - A response's type depends on its request: GET /users/{id} answers with a user or a
    404, never an order. That is a dependent function, Π r : Request. Response(r).

## Decision

### 1. Every level of the tree is explicit: a parent's ports are summaries

- **Every port a parent owns is a summary.** It stands for ports inside its element that
  cross the element's boundary, and isn't waiting to be delegated. Nothing marks it: a
  port is a summary because its element has children. When a leaf gains children, its
  ports become summaries where they are, and its connections keep their meaning. S7 (a
  port not delegated) and S9 (an unbacked list on a parent's own port) are retired.
- **A summary connection** is a connection with a summary port at one end or both, between
  elements neither of which contains the other. Another connection **lies under** it when
  its source is owned by the summary's source element or a descendant of it, its target
  likewise by the summary's target element or a descendant, and at least one of the two
  by a descendant. Two connections between the same two elements, such as two summaries,
  don't lie under each other.
- **A connection's siblings** are the two children of the lowest common ancestor of its
  ends' elements that contain them (or the two top-level elements that do). A connection
  that isn't between its siblings themselves **crosses** between their subtrees.
- **Absence means absence** (2026-11-29). Two siblings are related only by what is
  declared between them, so where nothing connects two siblings, nothing connects their
  subtrees. Every crossing connection lies under a summary connection between its
  siblings, even when it is the only one crossing that way (2026-12-04): the relation
  between two siblings is always a record of its own, at their level. Only the siblings
  under the lowest common ancestor need one: the
  levels between them see the connection through its derived exposure
  (record-format §3.9). A summary below the siblings, such as from a slice to another
  layer, crosses between their subtrees too, so it lies within theirs, and bounds the
  connections under it in turn.
- **What absence means, for P14 and SF3.** P14 (declarations denote sets) and SF3 (saying
  less means a larger set, and checks never demand more) are about what a record's fields
  allow: an absent type is `any`, absent kinds are unknown. The list of records is closed,
  and already read so: an unlisted connection between two leaves means they don't
  connect, and D2 (an undeclared dependency) holds the code to the declared `requires`
  connections. This rule extends the closed list from the leaves to every level of the
  tree. FOUNDING P14, structure-format §1 and partial-knowledge's PK2 (defaults are the
  top set) say so in their text, from this ADR's acceptance.
- **In templates too.** The rule holds in a template context as in the model, so a
  template carries the summary connections between siblings that its own crossing
  connections need, and using it writes their images with the rest. A template without
  them would give every instance a G11 (a crossing connection no summary holds). Images
  of summaries conform as any image does, each interval within its template record's
  (record-format §3.5).
- **A summary is the sum of the connections under it** (2026-12-04). Its kinds are the
  union of theirs, not one event's in several graphs as a connection's kinds are
  (ADR 0015 §3), and its type is the union of their types. So one summary holds `requires`
  connections and `data` connections alike, and its `must` may name both kinds: it is
  then definitely an edge of each graph.
- **G11, the bound** (the `may` side). A crossing connection that lies under no summary
  connection between its siblings, or under none that holds it. A summary holds a
  connection when every kind the connection may have lies within the summary's `may`, read
  as record-format §2.3 reads an upper bound, and the connection's type lies within the
  summary's type. This is the order of a part within a sum, not of an image within its
  template: that order would also ask each connection for every kind the summary must
  have, and so one summary for each set of kinds. Several summaries between the same two
  elements are alternatives, such as one per API a server offers. G11 is graded as images
  within templates are; where the siblings have no summary connection at all, it is a
  warning, or info while either of them is before `implementation`, once for each pair
  and direction.
- **G11 proposes the smallest summary that holds.** With the finding comes one summary
  connection for the pair and direction: its kinds the union of the crossing connections'
  kinds, `must` and `may` alike, and its type the union of their types (`A | B`). It joins
  summary ports on the siblings: existing ones whose kinds and type allow it, or new ones
  whose kinds give only a `may`, since a port bounds its connections, and whose type is
  the summary's. The write result of a `create` or `link` that makes a crossing connection
  no summary holds offers it; a flag on `link` and `create` makes it with the connection;
  and guided `init` proposes summaries as it proposes connections
  ([ADR 0038](0038-init-as-pattern-matching.md) §8). Nothing proposes a summary of type
  `any` or of unknown kinds: one says almost nothing, and is a possible edge in every
  graph.
- **The ports it summarises.** A summary port summarises, for each of its summary
  connections, the ports owned by its element's descendants at the inner ends of the
  connections under that one: for a consuming summary, their targets; for a producing
  one, their sources. They are derived from the connections and never stored. *Standard:*
  UML's delegation connectors, from an outer port to its parts' ports.
- **Coverage, G12** (the `must` side). A consuming summary port is covered when the ports
  it summarises together accept everything its type allows: an API's server handles
  every operation. A summary connection with something under it is covered when each kind
  in its `must` is one that some connection under it must have (definitely covered), or
  may have (possibly). **G12** where either isn't, including a summary port that
  summarises no port yet: a warning, or info while its element is before
  `implementation`. A summary port of type `nothing` is always covered, and a summary
  connection with nothing under it yet is a claim at its own level, not checked for its
  kinds. This takes S7's place in top-down modelling, and says how much of the summary
  the children have taken, not only that none has. A producing summary port has no
  coverage of its type: its children may send part of what it allows (§4).
- **Relations.** In a parent's input-to-output relation (record-format §3.9), and in the
  paths invariants follow, a summary connection is entered and left through the ports
  under it:
  - its producing end is affected by an input when the input affects one of the sources
    under it, definitely when it definitely affects one;
  - its consuming end affects an output when one of the targets under it does, and
    definitely only when every one of them does definitely, since which of them a value
    reaches isn't said: the summary is their sum. While its port isn't covered, it may
    also affect every other output the children provide.
  - A summary with nothing under it is read as a parent's own port is today: an input
    that may affect every output the children provide, or an output that every input and
    `unmodelled` may affect.
- **Lists, G14.** A producing summary may keep an `affected_by` list. Lists are exact
  (ADR 0018), so it must hold every input that the relation composed from the ports it
  summarises holds definitely, and only inputs that relation holds possibly, a port
  counting for each summary that summarises it. **G14** where it doesn't: a warning, or
  info while its element is before `implementation`, since the children's lists are the
  ones code backs. Until the summary summarises a port, its list holds in place of the
  composition, as today, without a finding.
- **Invariants hold over summaries** (2026-11-29). Summary connections are edges of their
  kinds' graphs, as any connection is, and a summary has to be specific enough to keep the
  invariants. By the relations above, a summary over finer connections adds no definite
  path that they don't have; the paths it adds are possible ones, G10 warnings (an
  invariant possibly violated), and narrowing its kinds or splitting it into alternatives
  removes them. A summary with nothing under it yet is a definite edge, as today: "the
  operations layer requires the core" breaks an invariant that forbids it, before any
  slice does. An invariant that names a summary port names the ports it summarises too,
  so `unless_through = [<summary>]` lets through a path along any connection under its
  summary connections.
- **Lifted edges** are covered by a summary connection over `requires` as by any
  connection between ancestors (D2, unchanged): it was already read as a summary. D3 (an
  unsupported connection) needs some import from the source's subtree to the target's.
- **Coupling.** Summaries over `requires` are edges of the declared graph between
  parents, beside their children's. Which elements coupling counts, parents beside their
  children or not, was already open (ADR 0034 §7); a measure for each level, one cut of
  the tree at a time, answers it, and is a matter for that ADR. The figure over the
  extracted graph is still the one to watch (friction log, 2026-11-17).
- **Moving a port** to a child, ADR 0013 §4's delegation, stays an ordinary `update` of its
  `element`, quicker than a new port and connection while a summary summarises no port.
  Nothing asks for it any more.
- **pernocta's model** (counted on 2026-12-04). Of its 89 connections, 36 cross between
  siblings' subtrees, in 22 ordered pairs of siblings: 22 G11s, one for each pair and
  direction. G11 proposes one summary connection for each, four of them over both
  `requires` connections and `data` or `trigger` ones, with at most 8 summary ports, on
  `core`, `interfaces`, `operations` and `pernocta` (today's two layer ports may serve):
  30 records, taking the model from 256 to 286, about 12.0 per thousand lines. Neither of
  its two invariants (slices never require slices; the core never triggers its frontends
  except through the project's files) is broken by them, by reading their paths; fourteen
  of the summaries have one connection under them, and repeat it. The
  `operations → core` connection is between the siblings
  themselves, a summary over `requires` of type `nothing` with nothing under it, so it is
  covered, and its ports' two S7 infos go.
- *Considered:*
  - the draft of 2026-11-20, an attribute `summary` with delegation as the default. It
    gave one record two readings, and kept S7 on every port meant for all children.
  - the revision of 2026-11-28, in which two siblings with no summary between them were
    unconstrained. A parent's relations then had to be read off its children's, and a
    view of the parents showed only what someone had chosen to summarise.
  - a summary as a bound and not an edge, with invariants checked only on the finest
    connections. It avoids the possible paths a coarse summary adds, but lets a summary
    say what the invariants forbid.
  - a lone crossing connection, the only one crossing that way, counting as the summary
    between its siblings (2026-11-29). It made 12 summaries on pernocta instead of 22, but
    added an implicit rule to read the model by, and an algorithm to apply it, where an
    explicit record says the same.
  - one summary for each set of kinds (2026-11-29). G11 then used the order of an image
    within its template, which asks every connection for the summary's `must` kinds; a
    sum's kinds are the union of its parts'.
  - kinds and types as one type, or a connection carrying a union of terms, each a set of
    kinds with its payload type (2026-12-04). A summary's kinds and type are two unions,
    so which payload travels as which kind is lost: `requires` of `nothing` with `data`
    of `json:X` reads as though `json:X` might travel as `requires`. Terms would keep the
    pairing, but they change the kind and type system, which ADRs 0013 and 0015 separated
    for reasons that still hold: graphs need closed-world kinds, and a pure trigger's
    payload is `nothing`. Not part of this ADR: a friction-log entry in which the pairing
    matters would ask for its own.
  - storing the ports a summary summarises, as UML stores delegation connectors. It
    would add a record for each one, and could disagree with the connections it repeats.

### 2. HTTP messages are a type, and an API is a subtype of it

- An `http` pack defines `http.request` and `http.response`: every request and every
  response an HTTP exchange can carry. An `openapi` pack declares a domain with the `set`
  and `type_source` capabilities. Its values are sets of requests or sets of responses, and
  each one implements `http.request` or `http.response` (pack-api §5, `implements`).
- **An API is a subset of HTTP's messages.** `openapi:@api.yaml#/paths/~1users~1{id}/get`
  names the requests of one operation, and `openapi:@api.yaml` the requests of all of
  them. OpenAPI's matching rules make operations' requests disjoint, so the document's
  requests are the sum of its operations'. A client that uses some operations sends a type
  that lies within the document's, which lies within `http.request`. "A particular API is
  a restriction of HTTP, a subtype" is containment, which the domain's `leq` decides.
- **An operation's responses are a sum by status**: for each status the document gives
  (with ranges, such as `4XX`, and `default`), the bodies it allows. `200` with a `User`,
  or `404` with an `Error`.
- **HTTP's own responses.** A client also receives responses that no handler writes:
  from authentication (401, 403), from limits (408, 413, 429), and from servers, proxies
  and gateways (500, 502, 503, 504). The `http` pack names them, as
  `http.generic_response`. The replies to an API's requests are the responses the document
  gives, and the generic responses it doesn't rule out: every HTTP API is wrapped in the
  same type. Where the layers that add them are modelled, such as a gateway or a
  middleware element, each adds its own on its own reply connection. Where they aren't, the
  wrapper says what may arrive anyway (PK2: saying less means a larger set).

### 3. Replies are derived from requests

- A reply connection may say which request connection it **`answers`**: a field,
  `answers = "C-…"` (record-format §3.3). Its type must lie within the domain's `replies`
  to the request connection's type: **G13** where it doesn't, graded. `replies(value)` is a
  new optional method of a domain (the pack API's next minor version).
- A reply connection with no type of its own takes the derived replies as its type, as a
  connection takes its template connection's type today (types.md §1). G9, a type
  mismatch, then grades it against the consuming port. So a client whose port accepts only
  `200 | 404` is told that a `503` may arrive: what the API can return is what its client
  must handle.
- This is the dependent type at the level pernocta models: a connection carries a set of
  requests, and its replies are the union of each request's replies.

### 4. The server covers the API, and each client uses part of it

The edge the project owner described is a summary connection (§1). The client and the
server are parents, so their ports are summaries, joined by one connection of type
`openapi:@api.yaml`.

- Each of the client's children sends the requests of some operations: a type within the
  API's (G11). This is the sum side: the client chooses.
- The server's handlers together accept every operation (coverage, G12). This is the
  product side: one handler per operation.
- Replies run the other way, between the same children, each one saying which request
  connection it `answers`.

### 5. A compatible version is a subtype in the other direction

- A new version of an API keeps its clients working when it accepts at least every request
  the old one did, and returns, for each, at most the responses the old one did. This is
  function subtyping, contravariant in requests and covariant in responses. It isn't
  "lies within", which is the order of §2.
- `diff` ([ADR 0029](0029-structural-diffs.md)) reports a type source whose new revision
  fails that, where the domain's `leq` can decide it.
- oasdiff, the established checker, has hundreds of detailed rules, and pernocta doesn't
  rebuild them (P4). An integration runs it in CI (P5).

### 6. Other formats

The same holds for protobuf and gRPC (a service is a product of its methods), AsyncAPI
(one-way messages, without replies), JSON-RPC, and MCP's tools: one pack per format.

### Not covered

- **State and order across exchanges:** logging in first, a resource's states, links a
  response offers to follow.
- **Streams:** server-sent events and WebSockets carry a sequence of messages, not one
  exchange.

Both need sequences (ADR 0017 §8, deferred) or session types.

## Consequences

- record-format §3.3 (`answers`), §3.8 (a summary in an invariant), §3.9 (a parent's
  ports are summaries), §6 (S7 and S9 retired; G11 to G14, reserved in the glossary's
  §3.7) and §11; pack-api §5 (`replies`); `packs/http/` and `packs/openapi/`.
- §1 changes what a record means, not its fields, so it is a format revision whose
  migration in `tools/` changes only `format`. pernocta's model then has 22 G11s,
  resolved by the thirty records G11 proposes.
- G11's proposal is a new key in write results, and the flag a new optional field of
  `create`, so the core API's minor version rises (ADR 0035).
- Where today's code assumes otherwise, for §1:

  | Assumption today | Change |
  |---|---|
  | `store/integrity.py`: S7 on every port an element with children owns, and S9 on its list | both retired; G11, G12 and G14 in `check/`, which knows kinds and types |
  | `model/model.py`, `_compose`: an input a parent owns "hasn't been delegated", so it may reach any output the children provide | a summary connection entered and left through the ports under it; today's reading while nothing is under it |
  | `check/invariants.py`, `_build`: the same reading of a parent's own input, in the paths invariants follow | as `_compose`, per summary connection |
  | `check/invariants.py`: a port in `unless_through` and in `from` and `to` is only itself | a summary port with the ports it summarises |
  | `check/edges.py`, D2: a connection between ancestors covers imports between descendants | unchanged |
  | `metrics/coupling.py`: declared edges are connections between their ports' owners, parents among them | unchanged; the edges between parents become many more, and ADR 0034 §7's open question is sharper |
  | `authoring`: a write reports the findings it adds | and, for a G11, the summary that would resolve it |
  | tests asserting S7 and S9 (`tests/kernel/test_store_findings.py` and others) | G12 and G14 in their place |

- **Measured by** (ADR 0031):
  - §1, on pernocta: the S7 infos it removes; the 22 G11s, and records per thousand
    lines before and after their proposals are applied (10.7, then about 12.0); G11s
    later, each judged a connection added carelessly or a summary to widen; G10 warnings
    that summaries add, each judged a summary too coarse or noise; and G12 infos in
    top-down work, against the S7 infos they replace;
  - §2 to §4, on a repository with an OpenAPI document, chosen as
    [test-repos.md](../test-repos.md) says: statuses found unhandled (G9) and operations
    found uncovered (G12), each judged useful or noise in the replay harness; and records
    per thousand lines with one summary connection, against one connection per operation.
