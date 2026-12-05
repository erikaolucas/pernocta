# ADR 0037: Templates for architectures: repeated parts, closed parents and order

**Status:** accepted (2026-12-04, project owner; proposed 2026-11-20). Five additions in
three format revisions (§7), each implemented when the friction log asks for it (ADR 0031
§5), after [ADR 0039](0039-apis-as-types.md) §1.
**Amends, when implemented:** [ADR 0017](0017-templates.md) §2 and §6 and
[ADR 0026](0026-tree-model-and-instance-records.md) §2 (one image per template record per
instance); record-format §3.5, §3.8 and §6 (M1 and M2 reworded; M4 and M5); api.md §4.10
(`use_template`).
**Asked for by:** the project owner, 2026-11-18 ("the rule 'no children share a requires
connection' is one that a template should be able to express. Then both the operations and
interface slices are VSA template instances"), and 2026-11-20: plan every addition up to
ordered images, and choose a small, intuitive set of templates that compose into any
architecture.
**Friction log:** 2026-11-16 (the independence rule had to be written again for every new
slice; a kind selection in a template, once copied, selects the whole model's elements);
2026-11-20 (pernocta's two layers can't be instances of one template).
**Builds on:** the research note [architecture-patterns.md](../design/architecture-patterns.md).

## Context

Today a template is a fixed set of records ([record-format §3.5](../spec/record-format.md#35-templates-and-instance)):

- In each instance, each template record has exactly one image: none is M2, an incomplete
  instance, and two are M1, a broken mapping.
- An image may have extra children, ports and connections.
- A copy of a template invariant names fixed images.
- A model invariant can name `kind:<element kind>`, which selects every element of that
  kind in the whole model, not within one instance.

So pernocta's operations layer, with thirteen slices, and its interfaces layer, with two,
can't be two instances of one template for vertical slices. Their rule is one model
invariant over the kind `custom.slice`.

The research note evaluates 61 common architectures. 23 encode fully today, 47 with the
first three additions below, and 57 with all five. The four left need repeated groups
(backends for frontends; sidecars, unless each proxy is modelled inside its service),
recursion (presentation–abstraction–control) or a check across revisions (a published
interface).

## Decision

### 1. Multiplicity

- A template element may say `multiplicity`: how many images it may have **for each image
  of its template parent**, or in each instance for a participant. It is written as UML
  writes it: `"1"`, the default and today's rule, `"0..1"`, `"0..*"`, `"1..*"` or
  `"2..5"`. A record with a range that allows more than one image is **repeated**. Model
  records never have a multiplicity.
- **What repeats with it.** Each image of a repeated element has its own images of the
  element's descendants and ports. A template connection has one image for each image of
  the innermost repeated element that contains one of its ends and not the other: each
  slice's `requires` connection to the API. When two such elements exist, the template
  must say how their images pair (§5's `pairs`, or repeated groups, which aren't
  planned), and is refused until it does.
- A template port or connection may say `multiplicity = "0..1"`: optional for each image
  of its element, such as a slice that needs nothing from the API.
- **Findings.** M1's "two images of one template record" becomes "more images than its
  multiplicity allows" (an error). M2's "no image" becomes "fewer images than its
  multiplicity needs" (a warning: incomplete is a valid state, P9).
- **Using a template** writes the fewest images each multiplicity needs, and `assign` may
  map a repeated record to several existing records. A new operation, `add_image`
  (`pernocta template add` on the command line), adds one image of a repeated record to
  an existing instance, with its descendants, ports and connections.

### 2. Image references

- A template invariant that names a repeated record stands for all its images in the
  instance. A path from an image back to itself doesn't count, as for `kind:` members
  today, so `from` and `to` naming one repeated record say that its images are independent
  of one another: "slices don't require one another".
- **A copy keeps the reference.** A copy names a repeated record by the template record's
  reference, `<owner>:<ID>`, standing for all its images in the copy's instance, including
  images added later. It is a selection scoped to one instance, as `kind:` is a selection
  scoped to the model. This answers the friction-log entry of 2026-11-16: a template that
  needs "every slice" names its repeated record, not a kind.
- A copy may still name images by ID, as copies do today, and G8 (a copy weaker than its
  template) accepts either.
- *Considered:* copies that list image IDs, rewritten whenever an image is added, with G8
  catching a stale one. That needs no new member form. But every added image would edit
  every copy, and §4 and §5 need the instance when the invariant is checked anyway.

### 3. Closed children

- A template element may say `closed = true`: an image of it has no children but images of
  the template element's children, in the same instance. "Every child of the layer is a
  slice", so the slices' invariant covers every child of the layer. The default stays
  open (SF3: a check never demands what wasn't said).
- **M4** (error): a child of a closed element's image that images none of the template
  element's children in that instance.
- Ports and connections stay open; closing them waits for an entry that asks.

### 4. Per-image invariants

- A template invariant may say `for_each = "<repeated template element>"`. It is checked
  once for each image of that element. References to records inside the element stand for
  that image's images, and a reference to the element itself for its *other* images.
  References to records outside it stand for all their images, as in §2. "Each module is
  entered only through its own API" is `for_each = module`, `from = [module]`,
  `to = [module.internals]`, `unless_through = [module.api]`.
- Inside a closed parent, "the other images" are everything else the parent holds.
- There is one copy per instance, as for any invariant. G10 (an invariant violated in the
  model) and D10 (a forbidden dependency in the code) check it once per image and name the
  image in their findings. G8 requires the same `for_each`.

### 5. Order

- A repeated participant, or a repeated child of an element that isn't repeated, may say
  `ordered = true`: its images form a sequence. The sequence is kept on the instance
  record, `order = { "<template record>" = ["E-…", "E-…"] }`, first to last, so inserting
  an image changes one line of one record instead of renumbering images. **M5** (error):
  an `order` that doesn't list exactly the record's images.
- **Invariants by position** name one ordered record in both `from` and `to`, and say
  `positions`:
  - `backward`: no path from an image to an earlier one. This is relaxed layers, top
    first ("no layer requires a higher one"), and a pipeline whose data only flows
    forward.
  - `skipping`: as `backward`, and no path from an image to any image after the next one,
    except through the next. This is strict layers.
- **A template connection** between two ports of one ordered record, with `pairs =
  "next"`, joins each image to the next one: "stage *i* feeds stage *i* + 1".

### 6. The architecture pack: seven primitives that compose

Templates for architectures ship in one pack, `architecture`: a few templates, each of
which says one thing, rather than one template per pattern.

| Primitive | Parts | What it says | Needs |
|---|---|---|---|
| `layers` | layers, repeated and ordered, top first | no layer reaches a higher one; strict: only the next one | §1, §5 |
| `pipeline` | stages, repeated and ordered | data only flows forward; each stage feeds the next | §1, §5 |
| `independent` | a parent, closed; parts, repeated | the parts don't reach one another, though they may share what is outside the parent | §1–§3 |
| `hub` | a hub; spokes, repeated | spokes reach one another only through the hub | §1, §2 |
| `gateway` | an inside; a gate; an outside | the outside reaches the inside only through the gate | today |
| `modules` | modules, repeated, each a gate and internals | each module is entered only through its own gate, and modules form no cycle | §1, §2, §4 |
| `inversion` | a host; extensions, repeated | the host triggers extensions it doesn't require, and they require it | §1, §2 |

- **Composing.** An architecture is several instances over the same elements, since one
  element may image records of several instances (ADR 0026 §2), and instances nested in
  images. Hexagonal is `layers` (adapters above the application), `independent` (the
  adapters) and `inversion` (the application triggers its driven adapters). Vertical
  slices are `independent` in each layer, `inversion` (the API triggers the slices that
  register with it) and `gateway` (from one layer to the other only through the API).
  Model–view–controller is `layers` (view and controller above the
  model) and `inversion` (the model notifies its views). A request and its reply, and an
  API between two parents, are [ADR 0039](0039-apis-as-types.md)'s.
- The research note's §5 composes each of its 61 patterns from these: 57 fully, and the
  four above with the gaps they have.
- **Choosing the graph.** `independent`, `hub`, `gateway` and `modules` are used over
  `requires`, `trigger` or `data`, by pattern. Either the pack has one template per graph
  where it's used, which needs no new semantics, or a template invariant may leave out its
  `kind`, each copy naming its graph and `use_template` asking for it, which is one
  template each and a small change to the format. **Recommended:** the second, when the
  pack is written; the first until then. *Considered:* invariants over a pack kind that
  refines all three core kinds, which each copy broadens to its graph, as G8 already
  allows. It needs nothing new, but a copy left unbroadened would check nothing, and say
  nothing about it.

### 7. Stages, and what each changes

1. **Revision A** (the format's next minor version): §1–§3, tested by modelling pernocta's
   interfaces and operations as two instances of one project template,
   `custom:vertical_slices`. It follows ADR 0039 §1, so the template carries the
   summary connections between the layers and the core that ADR 0039 requires.
2. **Revision B:** §4, when a modular monolith or a set of services is modelled.
3. **Revision C:** §5, when a layered repository is modelled. pernocta's kernel, with nine
   levels over its imports (2026-11-18), is a candidate.
4. **The architecture pack**, with guided `init` ([ADR 0038](0038-init-as-pattern-matching.md)).

Each revision adds optional fields, so its migration in `tools/` changes only `format`.

Where today's code assumes otherwise:

| Addition | Assumption today | Change |
|---|---|---|
| §1 | `check/templates.py`, `_instance`: one image per template record (`mapped: dict[str, str]`); a second image is M1 | images per record, counted per image of its parent |
| §1 | `_placement`: an image is inside *the* image of its template's parent | inside one of that parent's images in the instance |
| §1 | `_affected` (G7, an output affected by more than its template allows): one instance-wide map from template inputs to images | the map within each image of the element |
| §1 | `authoring/instances.py`, `instantiate`: `image` and `assign` map a record to one record | lists; and `add_image` |
| §1, §3, §5 | `store/specs.py`: `TEMPLATE_SPECS` are the model's record specs, with only `binds` refused | `multiplicity`, `closed`, `ordered`, `for_each`, `positions` and `pairs` in template specs only, as `binds` is already told apart |
| §1 | api.md §4.10: `assign` maps a part to one record | a list for a repeated record; the core API's next minor version |
| §2 | `check/invariants.py`, `members(model, refs, element_kinds)`: a reference resolves without its invariant. Four callers: G10 in `check/invariants.py`, D10 in `check/edges.py`, `get` in `api/reading.py`, `context_for_change` in `operations/context/work.py` | resolution takes the invariant, for its instance |
| §2 | `_strength` (G8): `mapped[r]`, one image per reference | a template reference covers its record; image lists are still accepted |
| §2 | `context_for_change`'s statements name members | "every image of `slice` in T-…" |
| §3 | record-format §3.5: "Extra children, ports and connections are allowed" | unless the template element is closed (M4) |
| §4 | an invariant holds once, for one set of members | G10, D10 and invariants' status loop over images |
| §5 | an instance record has only `template` | `order` (M5) |
| §5 | an invariant has shapes `no_path` and `no_cycle` only | `positions` on `no_path` |

What doesn't change: a `templates` entry stays `{ of, instance }` in every stage. Images
of a repeated record are told apart by their places (parent, element, ends), copies by
their instance, and the order lives on the instance. Conformance (G5 to G7) stays per
image.

## Consequences

- record-format §3.5, §3.8 and §6; api.md §4.10 and `add_image`; cli.md `template add`;
  the glossary's terms not yet implemented (§4), and M4 and M5 reserved (§3.7).
- `custom.slice` and its model invariant can go once pernocta's layers are instances; the
  kind stays if `check --stats` or a view still needs it.
- Not planned: repeated groups ("each frontend has its own backend"), recursive templates
  (M3 still refuses a template that follows itself), closed ports and connections.
- **Measured by** (ADR 0031): on pernocta, records per thousand lines before and after
  revision A, and the calls needed to add a slice (today an element, two ports, a
  connection and a kind; with `add_image`, one); M4 findings that caught a child added
  outside its layer's template; and, when the pack is written, how many of the research
  note's patterns its compositions encode, checked by modelling each in a fixture.
