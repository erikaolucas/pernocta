# ADR 0026: Containment is a tree; template instances are records

**Status:** accepted (2026-11-10, project owner, who decided the direction on
2026-10-30: a tree of parents and children, pernocta's own records with ports kept, no
Euler diagrams, templates applied to groups of records without an enclosing parent).
**Supersedes:** [ADR 0017](0017-templates.md) §2 (instance roots and `root` in `templates`
entries) and §7 (several parents); [ADR 0025](0025-transient-instances.md) (transient
instances) entirely; [ADR 0021](0021-views-and-scenes.md) §2 (overlapping containment).
**Amends:** [ADR 0003](0003-ids.md) (a `T-` prefix); [ADR 0013](0013-ports-parents-isolation.md)
(its exposure rule is restored as written). **Format:** record-format revision 13.

## Context

ADR 0017 made a template instance an element: the instance root, whose `templates` entry
names the template's root, with the instance's members as its children. The same template
applied several times around overlapping groups (A, B and C each talking to the other two)
then needed an element with several parents, so containment became a directed acyclic
graph. Everything after that followed from it:

- ADR 0021 drew several parents as an Euler diagram, with rule C2 (boxes overlap exactly
  where they share a descendant) and a fallback with badges when no drawing exists.
- ADR 0022's layout had to decide how the boxes of a cluster overlap, a problem of the same
  family as recognising graphs of boxicity 2, which is NP-complete, with an exact search
  below a size limit and a bounded one above it.
- ADR 0025 made instances *transient* because, drawn, they cluttered every view: in the
  spec example three instances of `call` became three boxes around one connection each.
- Paths stopped being unique addresses (`w.a` and `w.x.a` name one element), and the
  exposure rule of ADR 0013 needed a generalisation.

The spec example has four instance elements that stand for nothing in the system they
describe. The instance root was never the thing modelled; it was the handle the mapping
needed. ADR 0017 §2 explains why: without a root, the mapping would have to be inferred.
A record that names its instance gives the mapping the same handle without an element.

Everything else in ADR 0017 stands: templates are ordinary structure in a context of their
own, `templates` entries say what a record images, conformance is interval containment,
and element kinds are intervals.

## Decision

### 1. Containment is a tree

- **`parents` becomes `parent`:** one `E-` ID, or absent for a top-level element. A cycle is
  still finding S2.
- **Each element has one path**, its names from the top down, and that path is its address
  in the CLI and in MCP (record-format §2.1). Names are unique among siblings (S3).
- **Exposure is ADR 0013's rule as written:** a port is exposed by the owner's ancestors
  strictly below the lowest common ancestor of the connection's two ends. Composition is
  unchanged.
- **`binds` stay on leaves.**

### 2. A template is a directory of records; an instance is a record

- **A template is a template context of its own:** one directory under a pack's
  `templates/` or under `pernocta/templates/`, named in snake_case, holding
  `elements.toml`, `ports.toml`, `connections.toml` and `invariants.toml` as needed. It is
  referenced as `<owner>:<name>` (`messaging:request_response`, `custom:call`). Its records
  are referenced as `<owner>:<ID>` as today; IDs are unique within an owner's templates.
- **A template has no root.** Its top-level elements are its participants, and their
  images may be anywhere in the model, under any parents or none. A template element may
  have a `parent` within the template; its image's parent must then be that parent's image.
- **An instance is a record** in `model/instances.toml`:

| Field | Kind | Meaning |
|---|---|---|
| `id` | `T-` ID | A new prefix, "template instance" |
| `template` | `<owner>:<name>` | The template this instance follows |

- **`templates` entries name their instance:** `templates = [{ of = "<owner>:<ID>", instance = "T-…" }]`
  on elements, ports, connections and invariants. `root` is gone. Every entry names an
  instance; there are no instance roots.
- **The mapping is checked entry by entry, as before:** entries are grouped by instance and
  template record and counted. None is a missing image (M2, warning: the instance is
  incomplete, P9). Two or more, a port not on the image of its template port's element, a
  connection not between the images of its template's ports, a child element whose parent
  is not the image of its template parent, or an entry whose `of` is not a record of the
  instance's template, is a broken mapping (M1, error). An invariant is a copy, as before. An entry naming an instance that does not exist, or an instance naming a template
  that does not exist, is D7. Template cycles stay M3.
- **Conformance is unchanged** (ADR 0017 §3–§6, findings G5–G9).
- **Templates may still follow templates,** in their own context or another.
- **A record may follow several templates,** and the same template several times through
  different instances, as before. A, B and C in a ring are three instances of `peer_link`,
  with no X, Y or Z.

### 3. Transient instances are gone

An instance is never drawn as a box, so `transient` has nothing to decide. The field is
removed from elements and ADR 0025 is superseded. An exporter may draw an instance's
members as a group when asked ([ADR 0027](0027-exported-diagrams-gui-paused.md)).

### 4. No element in two systems

The one thing a tree cannot say is an element that genuinely belongs to two systems. ADR
0017 §7 expected this to be rare, and no fixture has needed it. If a project does, a later
ADR adds a non-containing grouping relation, drawn as a badge, which is how C4 and UML
handle the case. Containment itself stays a tree.

## Example

Three components inside `w` talk to each other over the project's template `peer_link`,
whose participants are `u` and `v` with a connection each way:

```toml
# model/instances.toml
[[instance]]
id = "T-1A2B3C4D"
template = "custom:peer_link"

[[instance]]
id = "T-1A2B3C4E"
template = "custom:peer_link"

[[instance]]
id = "T-1A2B3C4F"
template = "custom:peer_link"

# model/elements.toml
[[element]]
id = "E-AAAAAAAA"
name = "a"
parent = "E-WWWWWWWW"
templates = [
  { of = "custom:E-UUUUUUUU", instance = "T-1A2B3C4D" },
  { of = "custom:E-VVVVVVVV", instance = "T-1A2B3C4F" },
]
```

`a` is `u` in one instance and `v` in another. Its ports' and connections' entries name the
same instances, so each entry is checked on its own.

## Consequences

- **Record format, revision 13:** `parent` replaces `parents`; the `instance` record and
  `instances.toml`; `templates` entries carry `instance`, not `root`; `transient` removed;
  template contexts are one directory per template. The JSON Schemas follow.
- **ADR 0003:** `T-` joins the prefixes.
- **The spec example:** `cli_sync`, `sync_fetcher`, `sync_event_store` and `usgs_exchange`
  become instance records; `sync` has `quakelog` as its only parent; the project's
  templates split into `pernocta/templates/call/` and `pernocta/templates/usgs_fdsn_event/`.
  Testkit's templates split likewise.
- **Code:** `model` (one parent; `Instance`), `store` (record specs, the emitter's field
  order, loading template directories), `check/templates.py` (grouping by instance),
  derived exposure and paths, `authoring` and `use_template` (which writes an instance
  record and entries, or copies without them), the API and CLI, fixtures and tests. The
  derived-structure code for several parents is deleted.
- **No migration tool.** As with every revision so far, fixtures are rewritten by hand or
  by a one-off script in `tools/`. The loader refuses `parents` and `root` with a clear
  error naming this ADR.
- **ADR 0021 §2 and the clusters of ADR 0022 lose their reason to exist;** what becomes of
  layout is [ADR 0027](0027-exported-diagrams-gui-paused.md).
- **structure-format.md** §2–§3 and §6 and ADR 0017's example are revised; D-21 in
  structure-format §0 gains a note.

## Added on implementation (2026-11-10)

Implemented as record-format revision 13. Where the code differs from the text above, or
says more:

- **A record belongs to the template whose directory holds it.** The store records each
  template record's template when it loads (`Model.template_of`). A new record of a template
  context belongs to its top-level element's template (`Model.template_name`), so only a new
  top-level element or a new instance needs one named. A record that refers to a record of
  another template (its parent, element, ports, `affected_by` entries or invariant
  references) is refused at load.
- **Writing into the project's templates** takes the context `custom:<template>` for a new
  top-level element or instance, which creates the template if it is new; `custom` is enough
  for anything else (api.md §4.9).
- **`use_template` lost `name` and takes one `parent`** (api.md §4.10). With no instance
  root there is nothing to name: created participants take their template elements' names
  and go under `parent`. An assigned participant stays where it is; an assigned child
  element must already be inside the image of its template parent, since an element can't
  gain a second parent.
- **Paths in a template context start with the template's name** (`call.caller`), so the
  addresses of template records didn't change.
- **M2 is located at the instance record,** and messages name the instance's `T-` ID.
- **A template's own fields are lost.** Template roots carried a `version` (the example's
  `usgs_fdsn_event` had `semver:2.0.0`, testkit's three templates `testkit.version:1`).
  Nothing checked it, and a template now has no record to hold it. The friction log records
  it; a template manifest can come back if a template's version is needed.
- **`tools/migrate_r13.py`** migrated the spec example and testkit: each template root
  became its template's name, and each instance root an instance with the root's eight
  characters (`E-5WQX2E9N` became `T-5WQX2E9N`). The loader refuses `parents`, `root` and
  `transient`, and flat template files, naming this revision.
- **No views needed changing:** the example's one view never listed an instance root.
- 416 tests pass; pyright and ruff report nothing.
