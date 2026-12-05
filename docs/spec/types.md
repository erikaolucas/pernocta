# Types: what crosses a connection

> **Status: draft 1 (2026-10-22).** It records the type decisions (§0), from the review of
> 2026-10-14 onwards and as revised by later ADRs, and the type-expression language that
> carries them out (implemented in `src/pernocta/types/`).
> [record-format.md](record-format.md) gives the file syntax; [partial-knowledge.md](partial-knowledge.md)
> gives the interval semantics (`[must, may]`, `basis`) that every type below can carry.

## 0. Decisions

| # | Decision |
|---|---|
| T-1 | **Dependencies are ports and connections** (revised by [ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md) §3). There is no `depends_on`. "A imports library B" is a connection of the core kind `requires` from a port on A to a port on B. Packs may refine the kind where the mechanism matters, and give it a template; the old `mechanism` (import, link, include, …) is such a kind. What the import carries, the names it imports, may be modelled too, as a `data` connection from B to A with those names as its type (§6) |
| T-2 | **Connections carry types** (revised by [ADR 0016](../decisions/0016-connections-describe-themselves.md)). Ports say what they *can* produce or consume; a connection's own `type` says what *actually* crosses it ("A imports X and Z from B"), whether or not it follows a template. It may be only partly known (`basis` open or external) |
| T-3 | **Templates bound the connections that follow them** (revised by [ADR 0016](../decisions/0016-connections-describe-themselves.md) and [ADR 0017](../decisions/0017-templates.md)). A template connection's `type` is an interval that each image's `type` must lie within; it is often an upper bound alone, an abstract type (`{ may = "messaging.request" }`) that many pack-provided types implement. A reply's outcomes (results, refusals, errors) are values of its one type, not separate connections |
| T-4 | **A port has one job, in one direction, with one type** ([ADR 0013](../decisions/0013-ports-parents-isolation.md)). It either produces or consumes; a bidirectional exchange uses two ports on each side. Its type may be compound (`integer \| null`) and uncertain |
| T-5 | **JSON payload types are JSON Schemas**, until that gets out of hand |
| T-6 | **Names are snake_case**, unique among siblings (record-format §2.1) |
| T-7 | ~~Two roots, `data` and `dependency`~~ Superseded: connection kinds are a field (T-9) |
| T-8 | **Registry names put the owner first**: `python.function`, `messaging.request`, `custom.usgs_events_documented`. The generic concept (a request) is reached through `refines`, never inferred from the name (record-format §2.1) |
| T-9 | **Connection kinds are a field, not part of types** ([ADR 0013](../decisions/0013-ports-parents-isolation.md), [ADR 0015](../decisions/0015-kinds-graphs-invariants.md)). Elements have element kinds, and ports and connections connection kinds; each connection kind is a graph. The core defines `trigger`, `data` and `requires` (a static dependency, [ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md)); packs add more. Kinds form their own restricted type system (ADR 0015 §2): names in hierarchies, closed world, no type expressions. A pure trigger has type `nothing`. Types describe payloads only |
| T-10 | **Invariants** ("A does not cause B", "B is independent of A", no wait cycles) are top-level properties of paths in one kind's graph, checked through elements' `affected_by.<kind>` lists ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §6). They are not part of type expressions, and never filtered by type |
| T-11 | **An absent type is not knowledge.** A port or connection without a type is the interval `[⊥, ⊤]`: anything is possible, nothing is definitely accepted. A flow into an untyped port is therefore a *possible* mismatch, on purpose, and never *safe*. A port that accepts anything says so: `type = { exact = "any" }`. Ports are expected to get a type when they are created (project owner, 2026-10-20) |

## 1. Where types appear

| Place | Field | Meaning | Constraint |
|---|---|---|---|
| Template connection | `type` | What a connection following it may carry ([ADR 0017](../decisions/0017-templates.md)) | none on its own; often an upper bound alone |
| Port | `type` | What the port *can* produce, or *can* consume, depending on its direction | none on its own |
| Connection | `type` | What *actually* crosses the connection | Within the producing port's type, and within its template connection's type if it follows one. Graded against the consuming port (§4) |

When a connection's `type` is absent, it is `[⊥, ⊤]` (T-11). The checker then derives an
effective type: its template connection's type, if any, ∩ the producing port's type. It grades that
against the consuming port, shows the result as derived, and never writes it back (P2).

## 2. Type expressions

Every type field holds a **type expression**, written as text.

### 2.1 Atoms

| Atom | Form | Example |
|---|---|---|
| Top, bottom | `any`, `nothing` | `any` |
| Named type | a registry name: abstract, or an alias (§3) | `messaging.request`, `python.function`, `custom.usgs_events_observed` |
| Python symbol, two meanings | `python.type:<symbol>` is the instances of a class (what a call passes); `python.symbol:<symbol>` is the object itself (what an import carries). The same token, interpreted by two domains | `python.type:quakelog.decoder:Event`, `python.symbol:pydantic:BaseModel` |
| Inline domain value | `<domain>:<text>`, where the domain's pack defines the text | `json:{"type":"integer"}` |
| Type reference | `<domain>:@<path>#<fragment>`: a definition inside a *type source* file (§5), resolved by the domain's pack | `json:@pernocta/types/usgs_events.schema.json#/$defs/observed` |

### 2.2 Operators

| Expression | Meaning |
|---|---|
| `A \| B` | Union: a value of A or of B |
| `A & B` | Intersection: a value of both A and B |
| `A*` | A collection of zero or more items, each of type A ("repeated AND") |
| `{A, B, …}` | A collection of exactly these items: one of type A, one of type B, … |
| `( … )` | Grouping |

Grammar:

```
type  = alt
alt   = inter ( "|" inter )*
inter = post ( "&" post )*
post  = atom "*"?
atom  = "any" | "nothing" | registry-name | domain-value | domain-ref
      | "(" type ")" | "{" type ( "," type )* "}"
```

**Where domain text ends.** Inside an expression, a domain value's text runs until the
first whitespace, `|`, `&` or `,` outside brackets and double-quoted strings, or an
unmatched `)` or `}`. So `json:{"type":"integer"}` and `python.symbol:pydantic:BaseModel`
need no quoting. A `*` straight after domain text belongs to the text, so a collection of
domain values is written `(json:…)*`. A domain whose canonical text would break these
rules (spaces, a top-level `|`) is referenced from a type source or a named alias instead.

The canonical text is produced by the core:
- `*` binds tightest, then `&`, then `|`
- one space around `|` and `&`
- `, ` inside braces
- no space before `*`; a domain value under `*` is parenthesised
- atoms in their domain's canonical rendering
- union and intersection members sorted by their canonical text, nested ones flattened
- absorption applied: `a & (a | b)` is written `a`, and `a | (a & b)` is written `a`

### 2.3 Subtyping (three-valued, P14)

`A ⊑ B` answers yes, no or unknown. The rules are **sound but incomplete**: a yes or no is
always right, and anything the rules can't settle is unknown, with the reason
(`src/pernocta/types/engine.py`; a property test checks soundness against brute-force sets).

| Case | Rule |

|---|---|
| Same domain | Ask the domain's pack (`leq`) |
| Named types | Follow `refines`, any number of parents (abstract), or expand the alias |
| Domain value ⊑ abstract type | Yes if the domain's pack declares that its values implement that abstract type (a JSON pack: `messaging.request`, `messaging.response`), or that this particular value does (the Python pack, for a symbol that is a function) |
| `A \| B ⊑ C` | `A ⊑ C` and `B ⊑ C` |
| `C ⊑ A \| B` | Yes if `C ⊑ A` or `C ⊑ B`; if A and B share a domain, ask that domain about the union; otherwise **unknown** (incomplete, so graded as possible, never as an error) |
| `C ⊑ A & B` | `C ⊑ A` and `C ⊑ B` |
| `A & B ⊑ C` | Yes if `A ⊑ C` or `B ⊑ C`; if A and B share a domain, ask that domain about the intersection; otherwise **unknown** |
| `A* ⊑ B*` | `A ⊑ B` |
| `{X₁, …, Xₙ} ⊑ B*` | every `Xᵢ ⊑ B` |
| `{X₁, …, Xₙ} ⊑ {Y₁, …, Yₘ}` | Yes if the items can be paired so that each `Xᵢ ⊑ Yⱼ`. No only if the sizes differ, or some item has values outside every `Yⱼ`. Otherwise unknown: `{a\|b, c} ⊑ {a\|c, b\|c}` is true although no fixed pairing proves it |
| A domain value ⊑ `A \| B` | When the domain can split the value into single members (`atoms`), each member is checked against the union's parts, so the answer is definite |
| Collection ⊑ single value | No (an item is never a collection), unless the collection type is empty. **To revisit with usage data** (§7): treating a single item as a collection of one may prove useful |
| Emptiness | `A*` is never empty (it contains the empty collection); `{…}` is empty when an item is; abstract types are taken to be inhabited |
| `A* ⊑ {…}` | no, unless A is `nothing` |

## 3. Named types: abstract types and aliases

Named types are registry entries, provided by packs or by the project's `types.toml`:

- An **abstract type** has no definition, and refines any number of other named types
  (none makes it a root). Examples: `messaging.request`, `messaging.error`,
  `python.function`. Packs declare which of their domain values implement which abstract
  types.
- An **alias** has a `definition`, a type expression, and keeps long types readable at
  their use sites.

The core itself defines only `any` and `nothing`. Common abstract types (requests,
responses, events, errors) come from topic packs, such as a messaging pack, so the
core stays agnostic (ADR 0009, ADR 0015 §4).

## 4. Checks

For each connection, with *P* its producing port, *C* its consuming one, and, if it
follows a template, *t* the template connection it is an image of:

| Check | Rule | Outcome |
|---|---|---|
| Within the template | the connection's `type` interval within `type(t)` | disjoint: **error** (the declaration contradicts the template); otherwise graded like any interval containment |
| Producer can send it | the connection's `type` against `type(P)` | the four grades of partial-knowledge §5 |
| Consumer accepts it | the connection's `type` against `type(C)` | the four grades |
| Kinds fit | the connection's `kinds` within both ports' `kinds`, and within `kinds(t)` | graded like any set (ADR 0015 §2–§3, record-format §2.3, G1) |
| Images in place | *P* and *C* are the images of *t*'s ports, in the same instance | an error otherwise (record-format §3.5) |
| Code conforms (when bound) | What the language pack extracts from code, for example the names actually imported, against the connection's `type` | outside `may`: drift; inside: conforming |

pernocta models at the level of detail the system needs; modelling every import or
function call is possible but usually a misuse. So the code check is lifted:
- **Code inside one element** is that element's own business.
- **Code that reaches across element boundaries** (an import, a call) is matched against
  connections between those elements *or any of their ancestors*.
- **An extracted dependency that no such connection covers** is finding D2, an undeclared
  dependency: a warning, or info while either element is early. One connection between
  ancestors covers every import below them, so a system-level model needn't list every
  import.

## 5. Type sources

A **type source** is any file whose definitions types refer to: an OpenAPI document, a
`.proto` file, SQL DDL, a JSON Schema, a C header, an X-macro manifest. A reference
(`<domain>:@<path>#<fragment>`) names the file and the definition, and the domain's pack
resolves it.

`<path>` is relative to the root of whoever owns the file the reference is written in: the
project root for the project's files, the pack's directory for a pack's
([ADR 0014](../decisions/0014-packs.md) §1). So `json:@types/x.json#/a` in two packs names
two different files. The owner is part of the reference's identity, not of its text.

- **A connection's `type`**, or its template's, typically references the definitions in a
  type source.
- **Each port's `type`** comes from its own code, through the language pack.
- **The checks (§4) compare them.** When one side holds a hand-written duplicate of the
  definitions (mtbf's Zig externs copying `geometry_functions.def`), that duplicate is
  just a second type source, and any mismatch is a graded finding.
- **The index records which intervals reference which files**, so editing a type source
  re-checks exactly the connections and ports that depend on it. A missing file or
  fragment is a broken reference (D7).
- **Type sources pernocta writes itself** (for example a JSON Schema describing an
  external API that publishes none) live in `pernocta/types/`.
- **A file can also be bound to an element** if someone wants it in diagrams; that is
  optional and carries no type meaning.

## 6. Example: an import

The Python pack's import template: a root `import`, with an `exporter` and an `importer`,
a producing port on the exporter and a consuming one on the importer, and one connection
between them, of kinds `{ must = ["data"] }` and type
`{ may = "(python.class | python.function | python.module | python.variable)*" }`.

The model: an instance root wrapping A and B, and

| Record | Field | Value |
|---|---|---|
| Port on B (`exports`, produces, the image of the exporter's port) | `type` | `(python.symbol:b:x \| python.symbol:b:y \| python.symbol:b:z)*` |
| Port on A (`imports_b`, consumes, the image of the importer's port) | `type` | `{ exact = "any" }`: "I can receive anything" |
| Connection | `templates` | the image of the template's connection, in the instance |
| Connection, stage 1 | `type` | `{ may = "(python.function \| python.class)*", basis = "open" }`: not decided, but not variables |
| Connection, stage 2 | `type` | `{ exact = "{python.symbol:b:x, python.symbol:b:z}" }` |

Checks at stage 2:

| Check | Result | Why |
|---|---|---|
| Within the template | yes | The Python pack knows from B's code that `x` and `z` are functions |
| ⊑ `type` of B's port | yes | Both are among the three exported symbols |
| ⊑ `type` of A's port | yes, safe | It is exactly `any`. Were it absent, the flow would only be a *possible* mismatch: nothing would be known to be accepted (T-11) |
| Code | conforming, if A's code says `from b import x, z` | Importing `y` as well would be drift |

The same example runs end to end in testkit's names, from records through the registry to
the grades, in `tests/test_import_example.py`.

## 7. Open questions

1. **Is a single item a collection of one?** Today an item and a collection never overlap,
   which makes "a domain value ⊑ `(…)*`" a definite no. Matching a single item as a
   collection of one may turn out to be useful. Revisit once real usage data exists
   (flagged 2026-10-15).
2. ~~Does an absent port type mean "accepts anything" or "not known"?~~ Resolved
   (2026-10-20): not known, `[⊥, ⊤]`, and noisy on purpose; "accepts anything" is written
   `any` (T-11).
3. **Values within types.** Whether a reply's outcomes (status codes, enumerated results)
   should be modelled as values of its type, for documentation export or OpenAPI, is open
   (ADR 0016, ADR 0017). For now they appear only in requirements and code.
