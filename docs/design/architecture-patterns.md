# Architecture patterns as templates

> **Status: research note (2026-11-18, §5 added 2026-11-20).** Common software
> architectures, and how well templates could encode each one. It is the input to
> [ADR 0037](../decisions/0037-templates-for-architectures.md) (repeated parts, closed
> parents and order, and the architecture pack's primitives) and
> [ADR 0038](../decisions/0038-init-as-pattern-matching.md) (guided `init`). Nothing here
> is decided. Terms are as in the [glossary](../glossary.md).

## 1. What templates would need

Today ([ADR 0017](../decisions/0017-templates.md), [ADR 0026](../decisions/0026-tree-model-and-instance-records.md)),
a template is a fixed set of records. In each instance, each template record has exactly
one image (M1, M2). Extra records are allowed, so a template never closes a parent. A copy
of an invariant names fixed images. Model invariants can name `kind:<element kind>`
members, which select every element of that kind in the whole model, not within one
instance.

The table marks these additions, smallest first:

| Mark | Addition | What it lets a template say |
|---|---|---|
| × | **Multiplicity**: how many images a template element has per instance, as an interval (`{ may = "*" }`). Each image has its own images of the element's descendants, ports and connections | "any number of slices", "one or more adapters" |
| ∀ | **All images**: a template invariant naming a repeated element covers every image of it in the instance. A path from an image back to itself doesn't count, as for `kind:` members today | "slices don't require one another" |
| closed | **Closed children**: an upper bound on a template element's children, so its image has no children but their images | "every child of the layer is a slice" |
| per-image | **Per-image invariants**: an invariant inside a repeated element is copied for each image, naming that image's parts and the *other* images | "each module is entered only through its own API" |
| order | **Ordered images**, with invariants by position: lower, higher, next | "no layer requires a higher one", "stage *i* feeds stage *i* + 1" |
| group | **Repeated groups**: multiplicity over participants that containment doesn't relate | "each frontend has its own backend" |
| recursion | **Recursive templates**: images of a repeated element that follow the same template again. M3 forbids it today | "agents contain agents" |

The first three go together. Two more kinds of property recur, and they lie outside the
structure layer:

- **Behaviour over time**, such as retries, compensation, replay and eventual
  consistency, goes in requirements (structure-format SF2), or in a notation for sequences
  ([structure-format §14](../spec/structure-format.md#14-open-questions)).
- **Deployment**, such as replicas, separate processes and independent release, goes in
  attributes and element kinds. A component run as *n* replicas is one element with an
  attribute, not a multiplicity: multiplicity counts distinct parts.

## 2. Reading the table

- **Template**: the participants. × marks a repeated element.
- **Rules**: the invariants that make the pattern what it is, over `requires` (R),
  `trigger` (T) or `data` (D). "A ↛ B" is `no_path` from A to B, and "A ↛ B via C" adds
  `unless_through` C.
- **Today**: ● fully; ◐ partly, for a fixed number of participants (one template per
  number), or model-wide with `kind:` members.
- **× ∀ closed**: the same, with the first three additions.
- **Also needs**: what is still missing.
- **Evidence**: what guided `init` could detect the pattern from: R (imports, which
  pernocta extracts now), T (calls), D (data flow), or N (names and framework markers,
  which packs know).

## 3. The patterns

### 3.1 Dependency structure

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Layers, relaxed (Buschmann et al. 1996) | layers L₁ … Lₙ, top first | Lⱼ ↛ Lᵢ for *j* > *i* (R) | ◐ | ◐ | order | R |
| Layers, strict | as above | and Lᵢ ↛ Lⱼ via Lᵢ₊₁ for *j* > *i* + 1 (R) | ◐ | ◐ | order | R |
| N-tier: presentation, logic, data | three tiers | as strict layers; each tier a container | ● | ● | deployment | R, N |
| Hexagonal, ports and adapters (Cockburn 2005) | application; driving adapters ×; driven adapters × | application ↛ adapters, adapters ↛ adapters (R); the application reaches driven adapters by T alone | ◐ | ● | | R, then T |
| Onion (Palermo 2008) | domain model; domain services; application services; adapters × | inner ↛ outer, adapters ↛ adapters (R) | ◐ | ● | | R |
| Clean architecture (Martin 2012) | entities; use cases ×; interface adapters; frameworks | inner ↛ outer, use cases ↛ use cases (R) | ◐ | ● | per-image, for each use case's own boundaries | R |
| Vertical slices (Bogard 2018; ADR 0034) | layer, closed; slices ×; API | slices ↛ slices, API ↛ slices (R); the API reaches slices by T (registration) | ◐ `kind:` | ● | | R, N |
| Modular monolith | modules ×, each an API and internals | others ↛ a module's internals via its API (R); no cycle among modules | ◐ | ◐ | per-image | R, N |
| Microkernel, plug-ins (Buschmann et al. 1996) | core; extension API; plug-ins × | core ↛ plug-ins, plug-ins ↛ plug-ins (R); core ↛ plug-ins via the API (T) | ◐ | ● | | R, N |
| Shared kernel (Evans 2003) | contexts ×; kernel | kernel ↛ contexts, contexts ↛ contexts (R) | ◐ | ● | | R |
| Anticorruption layer (Evans 2003) | context; translator; foreign system | context ↛ foreign system via translator (R, D) | ● | ● | | R |
| Bounded contexts and a context map (Evans 2003) | contexts ×; the map's relationships | each context entered only through its published side (R, D) | ◐ | ◐ | per-image; the map's relationships (customer–supplier, conformist, …) as connection kinds | R, N |
| Big ball of mud (Foote and Yoder 1997) | none | none | ● | ● | | what is left |

### 3.2 Data flow

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Pipes and filters (Shaw and Garlan 1996); batch sequential | filters ×; pipes | filters ↛ filters (R, T); no cycle among filters (D) | ◐ | ● | order, for a single chain; batch against stream is behaviour | D, R |
| ETL; medallion (bronze, silver, gold) | stages | later ↛ earlier (D) | ● | ● | | D, N |
| Lambda architecture (Marz 2011) | source; batch layer; speed layer; serving layer | speed ↛ batch (D); serving reads both | ● | ● | | D, N |
| Kappa architecture (Kreps 2014) | log; processors ×; serving | processors ↛ processors (T, D) | ◐ | ● | replay is behaviour | D, N |
| Master–worker; MapReduce (Dean and Ghemawat 2004); scatter–gather | master; worker | workers reached via the master (T) | ● | ● | replicas are an attribute | T, N |

### 3.3 Events and messages

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Publish–subscribe; event-driven, broker topology (Richards 2015) | publishers ×; subscribers ×; broker | publishers ↛ subscribers via broker (T, D); neither requires the other (R) | ◐ `kind:` | ● | | R, N |
| Event-driven, mediator topology (Richards 2015) | mediator; processors × | processors ↛ processors via mediator (T) | ◐ | ● | | T |
| Implicit invocation; observer (Garlan and Notkin 1991) | announcers ×; listeners × | announcers trigger listeners (T) without requiring them (R) | ◐ | ● | | R against T |
| Enterprise service bus; SOA (Erl 2005) | services ×; bus | services ↛ services via bus (T, D) | ◐ | ● | routing and transformation are behaviour | R, N |
| CQRS (Young 2010) | commands; write model; projection; read model; queries | queries ↛ write model (D); the read model written only via the projection (D) | ● | ● | | N, R |
| Event sourcing (Fowler 2005) | command handlers; event store; projections × | the store written only by commands (D); each projection writes its own read model | ◐ | ◐ | per-image; append-only and replay are behaviour | N |
| Saga, orchestrated (Garcia-Molina and Salem 1987) | orchestrator; steps ×, each an action and a compensation | steps ↛ steps (T); steps entered via the orchestrator | ◐ | ◐ | order; compensation is behaviour | T, N |
| Saga, choreographed | participants ×; broker | participants ↛ participants via broker (T) | ◐ | ● | compensation is behaviour | T, N |
| Transactional outbox and inbox (Richardson 2018) | service; outbox; relay; broker | service ↛ broker via outbox and relay (T, D) | ● | ● | atomicity is behaviour | N |
| Staged event-driven architecture (Welsh et al. 2001) | stages ×, each a queue and a handler | each stage entered via its own queue (D) | ◐ | ◐ | per-image; order | D |
| Actor model (Hewitt et al. 1973) | actor types ×; mailboxes | actors ↛ actors via mailboxes (D): no shared state | ◐ | ● | live actors are behaviour | N, T |

### 3.4 Distribution

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Client–server (Shaw and Garlan 1996) | server; clients × | clients ↛ clients via server (T, D) | ◐ | ● | | N, T |
| Peer-to-peer | peer, connected to itself | none beyond the template's connections | ● | ● | discovery is behaviour | N |
| Broker (Buschmann et al. 1996) | clients ×; servers ×; broker; proxies | clients ↛ servers via broker (T, D) | ◐ | ● | | N |
| Service-based (Richards and Ford 2020) | user interface; services ×; one database | services ↛ services (R, T) | ◐ | ● | | R, N |
| Microservices (Lewis and Fowler 2014) | services ×, each with its own store | others ↛ a service, or its store, via its API (T, D) | ◐ | ◐ | per-image; independent deployment | N, R |
| API gateway (Richardson 2018) | clients ×; gateway; services × | clients ↛ services via gateway (T) | ◐ | ● | | N |
| Backends for frontends (Newman 2015) | frontends ×, each with its own backend; services × | each frontend reaches only its own backend (T) | ◐ an instance per pair | ◐ | group, or per-image | N |
| Sidecar; service mesh (Burns and Oppenheimer 2016) | services ×, each with a proxy | each service's traffic via its own proxy (T, D) | ◐ | ◐ | per-image; mostly deployment | N |
| Serverless functions | functions ×; event sources | functions ↛ functions via events (T) | ◐ | ● | deployment | N |
| Space-based (Richards 2015) | processing units; data grid; data pump; database | units ↛ database via data pump (D) | ● | ● | replication is behaviour and deployment | N |
| Cell-based | cells ×; router | cells ↛ cells (T, D) | ◐ | ● | cells are usually replicas: deployment | N |
| Strangler fig (Fowler 2004) | legacy system; new system; facade | clients ↛ legacy via facade (T) | ● | ● | progress over time: `lifecycle_status`, `diff`, `log` | N |
| Data mesh (Dehghani 2019) | data products ×, each with input and output ports and storage; platform | each product read only through its output ports (D) | ◐ | ◐ | per-image | N |

### 3.5 Shared data

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Repository; shared database (Shaw and Garlan 1996) | store; accessors × | accessors ↛ accessors via store (T, D) | ◐ `kind:` | ● | | R, D |
| Blackboard (Buschmann et al. 1996) | blackboard; knowledge sources ×; control | sources ↛ sources via blackboard (T, D); control triggers sources | ◐ | ● | opportunistic control is behaviour | R, N |

### 3.6 User interfaces

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Model–view–controller (Reenskaug 1979; Krasner and Pope 1988) | model; view; controller | model ↛ view, model ↛ controller (R); the model notifies views by T alone | ● | ● | | R, N |
| Model–view–presenter (Potel 1996) | view; presenter; model | view ↛ model via presenter (R, T) | ● | ● | | R, N |
| Model–view–viewmodel (Gossman 2005) | view; view model; model | view model ↛ view (R); view ↛ model via view model | ● | ● | | R, N |
| Presentation–abstraction–control (Coutaz 1987) | agents, each a presentation, an abstraction and a control, containing agents | agents meet only through their controls | ◐ | ◐ | recursion | N |
| Flux; Redux | actions; dispatcher; stores ×; views | views ↛ stores via dispatcher (T, D) | ◐ | ● | reducers' purity is behaviour | R, N |
| Entity–component–system | component storage; systems × | systems ↛ systems (R, T); systems ↛ systems via storage (D) | ◐ | ● | | R, N |

### 3.7 Control and interpretation

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Feedback loop: process control (Shaw 1995); MAPE-K (Kephart and Chess 2003) | sensor; controller; actuator; knowledge; managed system | the loop's connections exist, as template connections | ● | ● | timing is behaviour | T, N |
| Subsumption (Brooks 1986) | behaviour layers × | lower ↛ higher (R, T); higher layers suppress lower ones' signals, as a pack's connection kinds | ◐ | ◐ | order | N |
| Interpreter; virtual machine (Shaw and Garlan 1996) | engine; program; state | the program is data to the engine (D), not a dependency (R) | ● | ● | | N |
| Rule-based system | inference engine; rule base; working memory | rules are data to the engine (D) | ● | ● | | N |
| Reflection (Buschmann et al. 1996) | base level; meta level | meta ↛ base (R); the meta level adapts the base by T | ● | ● | adaptation is behaviour | N |

### 3.8 Runtime and integration

| Pattern | Template | Rules | Today | × ∀ closed | Also needs | Evidence |
|---|---|---|---|---|---|---|
| Circuit breaker (Nygard 2007); retry; rate limiting; throttling | caller; guard; callee | caller ↛ callee via guard (T) | ● | ● | the guard's states and timing are behaviour | N |
| Queue-based load leveling; competing consumers (Hohpe and Woolf 2003) | producer; queue; consumer | producer ↛ consumer via queue (T, D) | ● | ● | replicas are an attribute | N |
| Request–reply; asynchronous messaging (Hohpe and Woolf 2003) | requester; responder | a request and its reply, two connections ([structure-format §3.3](../spec/structure-format.md#33-two-roles-or-more)) | ● | ● | which reply answers which request isn't recorded | T, D |
| Claim check (Hohpe and Woolf 2003) | sender; store; channel; receiver | the channel carries a reference and the store the payload, as types | ● | ● | | N |
| Batch request | client; server | the request's type is a collection, `A*` | ● | ● | | N |
| Published interface (Fowler 2002) | an element or port marked published, as an attribute | it changes only compatibly from one revision to the next | ◐ | ◐ | a check across revisions | N |

## 4. What the table says

- **Today 23 of the 61 patterns encode fully, and 47 with the first three additions.**
  Most of the 24 gained share one shape: a set of interchangeable parts that reach one
  another only through a common base, or not at all. Hexagonal, onion, vertical slices,
  microkernel, publish–subscribe, the service bus, repository, blackboard and
  entity–component–system are all that shape.
- **Per-image invariants come next**, for 8 of the 14 left: the modular monolith,
  bounded contexts, event sourcing, SEDA, microservices, backends for frontends, sidecars
  and data mesh. All say "each part is entered only through its own …". In logical terms
  that is one variable used in several places of one invariant; all-image references only
  need a union of images. dependency-cruiser's `$1` back-references show that people
  write such rules already.
- **Order** is needed by 5 (layers relaxed and strict, an orchestrated saga, subsumption,
  SEDA). A fixed number of layers works today, one template per number.
- **Recursion** only for presentation–abstraction–control: leave it out. The last of the
  14, a published interface, needs a check across revisions, which `diff` could carry.
- **Behaviour or deployment** is part of 22 patterns. The structural part still encodes,
  and the rest is requirements or attributes.
- **Which graph.** The dependency patterns (§3.1) are rules over `requires`; event, UI
  and control patterns over `trigger`; data-flow patterns over `data`. Dependency
  inversion is where `trigger` and `requires` disagree: in hexagonal, observer, MVC,
  microkernel and vertical slices, a part triggers what it doesn't require. pernocta can
  say that because it has both kinds; tools that read only imports can't.
- **Evidence.** §3.1's patterns are detectable from imports, with names to tell members
  apart. The others need calls, data flow, or framework markers from packs.

**Precedent.**

- Acme's families with Armani's invariants (Garlan, Monroe and Wile 2000; Monroe 2001) are
  the closest earlier design: a style is a vocabulary of types and rules quantified over a
  system's components.
- UML puts a multiplicity on the parts of a composite structure.
- Graph transformation matches "every such part" with multi-objects (Fujaba's story
  diagrams) and amalgamated multi-rules.
- import-linter (Python) offers `layers` contracts, applied by `containers` to several
  packages at once, `independence` (vertical slices' first rule) and `forbidden`.
- ArchUnit (Java) has ready-made `layeredArchitecture()` and `onionArchitecture()` rules.
- dependency-cruiser (TypeScript) matches groups (`$1`), which gives per-image rules by
  path.
- Nx tags projects and constrains dependencies between tags, as `kind:` members do.

**The order of work** is ADR 0037 §7: multiplicity, image references and closed children
first, tested on pernocta's two layers; then per-image invariants; then order; then the
architecture pack.

## 5. A basis of primitives

The architecture pack needn't hold a template per pattern. ADR 0037 §6 proposes seven
primitives: `layers`, `pipeline`, `independent`, `hub`, `gateway`, `modules` and
`inversion`. Each pattern below is composed from them: instances over the same elements,
or nested in images. "Fixed parts" means a template's own participants and connections,
which every template has. The graph a primitive is used over is in brackets.

| Pattern | Composition |
|---|---|
| Layers, relaxed | `layers` (R) |
| Layers, strict | `layers`, strict (R) |
| N-tier | `layers`, strict (R); deployment as attributes |
| Hexagonal | `layers` (R: adapters above the application); `independent` (R: adapters); `inversion` (the application and its driven adapters) |
| Onion | `layers` (R: rings, outermost first); `independent` (R: adapters) |
| Clean architecture | `layers` (R); `independent` (R: use cases); `modules` for each use case's boundaries |
| Vertical slices | `independent` (R: the slices of each layer); `inversion` (the API triggers the slices that register with it); `gateway` (T: between layers only through the API) |
| Modular monolith | `modules` (R) |
| Microkernel | `inversion` (the core and its plug-ins); `independent` (R: plug-ins) |
| Shared kernel | `independent` (R: contexts); `layers` (R: contexts above the kernel) |
| Anticorruption layer | `gateway` (R, D: the translator) |
| Bounded contexts | `modules` (R, D); the map's relationships as connection kinds |
| Big ball of mud | none: what `init` finds when nothing matches |
| Pipes and filters | `independent` (R, T: filters); `pipeline` (D), relaxed for a graph of filters rather than a chain |
| ETL; medallion | `pipeline` (D) |
| Lambda | `pipeline` (D: source, batch, speed, serving); `independent` (D: batch and speed) |
| Kappa | `hub` (D: the log); `independent` (T, D: processors) |
| Master–worker | `hub` (T: the master); replicas as an attribute |
| Publish–subscribe | `hub` (T, D: the broker); `independent` (R: publishers and subscribers) |
| Event-driven, mediator | `hub` (T: the mediator) |
| Observer | `inversion` (announcers and their listeners) |
| Service bus | `hub` (T, D: the bus) |
| CQRS | `pipeline`, strict (D: commands, write model, projection, read model, queries) |
| Event sourcing | `gateway` (D: the store, written only through the command handlers); `modules` (D: each projection and its read model) |
| Saga, orchestrated | `hub` (T: the orchestrator); `independent` (T: steps), ordered; compensation is behaviour |
| Saga, choreographed | `hub` (T: the broker) |
| Transactional outbox | `pipeline`, strict (T, D: service, outbox, relay, broker) |
| SEDA | `pipeline` (D: stages); `modules` (D: each stage entered through its own queue) |
| Actor model | `modules` (D: each actor entered only through its mailbox) |
| Client–server | `hub` (T, D: the server); request and reply ([ADR 0039](../decisions/0039-apis-as-types.md)) |
| Peer-to-peer | request and reply between peers; fixed parts |
| Broker | `gateway` (T, D: servers reached only through the broker) |
| Service-based | `independent` (R, T: services); `hub` (D: the database) |
| Microservices | `modules` (T, D: each service and its store entered only through its API); `independent` (R: no shared code); request and reply |
| API gateway | `gateway` (T) |
| Backends for frontends | **not fully:** repeated groups; today one `gateway` instance per pair |
| Sidecar; service mesh | `modules` (T, D), where each proxy is inside its service; **otherwise** repeated groups |
| Serverless functions | `hub` (T: event sources); `independent` (R, T: functions) |
| Space-based | `gateway` (D: the database reached only through the data pump) |
| Cell-based | `independent` (T, D: cells); `gateway` (T: the router) |
| Strangler fig | `gateway` (T: the facade); progress as `lifecycle_status` |
| Data mesh | `modules` (D: each product read only through its output ports) |
| Repository; shared database | `hub` (T, D: the store) |
| Blackboard | `hub` (T, D: the blackboard); the control's connections as fixed parts |
| Model–view–controller | `layers` (R: view and controller above the model); `inversion` (the model notifies its views) |
| Model–view–presenter | `layers`, strict (R, T: view, presenter, model) |
| Model–view–viewmodel | `layers`, strict (R: view, view model, model); `inversion` (the view model notifies the view) |
| Presentation–abstraction–control | **not fully:** recursion; today one instance per level |
| Flux; Redux | `gateway` (T, D: stores changed only through the dispatcher) |
| Entity–component–system | `independent` (R, T: systems); `hub` (D: component storage) |
| Feedback loop; MAPE-K | fixed parts: the loop's connections |
| Subsumption | `layers` (R, T); suppression as a pack's connection kinds |
| Interpreter; virtual machine | `independent` (R: engine and program); the program as data, a fixed part |
| Rule-based system | `independent` (R: engine and rule base); the rules as data, a fixed part |
| Reflection | `inversion` (the meta level adapts the base level) |
| Circuit breaker; retry; rate limiting | `gateway` (T: the guard) |
| Queue-based load leveling | `gateway` (T, D: the queue) |
| Request–reply | request and reply (ADR 0039) |
| Claim check | fixed parts, with types |
| Batch request | request and reply, with a collection type |
| Published interface | **not fully:** an attribute, and a check across revisions (ADR 0039 §5 for APIs) |

So 57 of the 61 compose fully. `layers` or `pipeline`, the two ordered primitives, are part
of 17 compositions, `independent` of 18, `hub` of 13, `gateway` of 12, `modules` of 9 and
`inversion` of 7.
