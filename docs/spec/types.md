# Types: what crosses a connection

> **Status: draft 0 (2026-10-14).** It records the review decisions of 2026-10-14 (§0) and
> proposes the type-expression language needed to carry them out.
> [record-format.md](record-format.md) gives the file syntax; [partial-knowledge.md](partial-knowledge.md)
> gives the interval semantics (`[must, may]`, `basis`) that every type below can carry.

## 0. Decisions (review, 2026-10-14)

| # | Decision |
|---|---|
| T-1 | **Dependencies are ports and connections.** There is no `depends_on`. "A imports library B" is a connection between an *importer* port on A and an *exporter* port on B, under an import protocol. The old `mechanism` (import, link, include, …) is that protocol |
| T-2 | **Connections carry types.** Ports say what they *can* send or accept; the connection says what *actually* crosses ("A imports X and Z from B"). The connection's type must lie within the protocol's message type, and may be only partly known (`basis` open or external) |
| T-3 | **Every protocol message has a type**, often an abstract one (`request`, `response`) that many pack-provided types implement. A JSON document can be both a request and a response |
| T-4 | **A port has one job, in one direction, with one type** ([ADR 0013](../decisions/0013-ports-parents-isolation.md)). It either produces or consumes; a bidirectional exchange uses two ports on each side. Its type may be compound (`integer \| null`) and uncertain |
| T-5 | **JSON payload types are JSON Schemas**, until that gets out of hand |
| T-6 | **Names are snake_case**, unique among siblings (record-format §2.1) |
| T-7 | ~~Two roots, `data` and `dependency`~~ Superseded: connection kinds are a field (T-9) |
| T-9 | **Connection kinds are a field, not part of types** ([ADR 0013](../decisions/0013-ports-parents-isolation.md), superseding ADR 0012's effects). Ports, connections and protocol messages have `kind`: `trigger`, `data` or `unknown`. Both kinds carry typed payloads; a pure trigger has type `nothing`. Types describe payloads only |
| T-10 | **Isolation** ("A does not cause B", "B is independent of A") is a top-level constraint over paths, checked through elements' `affected_by` lists. It is not part of type expressions, and never filtered by type |
| T-8 | **Registry names put the owner first**: `python.call`, `python.import`, `custom.usgs_fdsn_event`. The generic concept (`call`) is reached through `refines`, never inferred from the name (record-format §2.1) |

## 1. Where types appear

| Place | Field | Meaning | Constraint |
|---|---|---|---|
| Protocol message | `type` | The most a message of this protocol can carry | none: it is the upper bound |
| Port | `type` | What the port *can* produce, or *can* consume, depending on its direction | none on its own |
| Connection | `carries.<message>` | What *actually* crosses, per message | Must lie within that message's protocol type (hard). Graded against both ports (§4) |

When a connection's `carries` is absent, it defaults to ⊤ (as everywhere, P14). The checker
then derives the effective type as protocol message type ∩ the producing port's type ∩ the
consuming port's type. It shows the result as derived, never writing it back (P2).

## 2. Type expressions

Every type field holds a **type expression**, written as text.

### 2.1 Atoms

| Atom | Form | Example |
|---|---|---|
| Top, bottom | `any`, `nothing` | `any` |
| Named type | a registry name: abstract, or an alias (§3) | `request`, `python.function`, `custom.usgs_events_observed` |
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
- union and intersection members sorted by their canonical text

### 2.3 Subtyping (three-valued, P14)

`A ⊑ B` answers yes, no or unknown. The rules are **sound but incomplete**: a yes or no is
always right, and anything the rules can't settle is unknown, with the reason
(`src/pernocta/types/engine.py`; a property test checks soundness against brute-force sets).

| Case | Rule |

|---|---|
| Same domain | Ask the domain's pack (`leq`) |
| Named types | Follow `refines` (abstract) or expand the alias |
| Domain value ⊑ abstract type | Yes if the domain's pack declares that its values implement that abstract type (the JSON pack: `request`, `response`), or that this particular value does (the Python pack, for a symbol that is a function) |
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

- An **abstract type** has `refines` and no definition. Examples: `request`, `response`,
  `error`, `python.function`. Packs declare which of their domain values implement which
  abstract types.
- An **alias** has a `definition`, a type expression, and keeps long types readable at
  their use sites.

The core itself defines only `any` and `nothing`. Common abstract types (requests,
responses, events, errors) come from topic packs, such as a messaging pack, so the
core stays agnostic (ADR 0009, ADR 0013 §6).

## 4. Checks

For each connection, and each message *m* of its protocol it carries, with *P* its
producing port and *C* its consuming one:

| Check | Rule | Outcome |
|---|---|---|
| Within the protocol | `may(carries[m]) ⊑ type(m)` | no: **error** (the declaration contradicts the protocol); unknown: possible |
| Producer can send it | `carries[m]` against `type(P)` | the four grades of partial-knowledge §5 |
| Consumer accepts it | `carries[m]` against `type(C)` | the four grades |
| Kinds fit | the connection's `kind` against both ports' and the message's | equal: fits; `unknown` on either side: possible; different: known mismatch |
| Code conforms (when bound) | What the language pack extracts from code, for example the names actually imported, against `carries[m]` | outside `may`: drift; inside: conforming |

pernocta models at the level of detail the system needs; modelling every import or
function call is possible but usually a misuse. So the code check is lifted:
- **Code inside one element** is that element's own business.
- **Code that reaches across element boundaries** (an import, a call) is matched against
  connections between those elements *or any of their ancestors*.
- **An extracted dependency that no such connection covers** is an info finding, not a
  warning. A system-level model shouldn't be flooded with every import.

## 5. Type sources

A **type source** is any file whose definitions types refer to: an OpenAPI document, a
`.proto` file, SQL DDL, a JSON Schema, a C header, an X-macro manifest. A reference
(`<domain>:@<path>#<fragment>`) names the file and the definition, and the domain's pack
resolves it.

`<path>` is relative to the root of whoever owns the file the reference is written in: the
project root for the project's files, the pack's directory for a pack's
([ADR 0014](../decisions/0014-packs.md) §1). So `json:@types/x.json#/a` in two packs names
two different files. The owner is part of the reference's identity, not of its text.

- **A connection's `carries`** typically references the definitions in a type source.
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

The protocol `python.import`, from the Python pack:

| | |
|---|---|
| Roles | `importer`, `exporter` |
| Message | `provide`: from `exporter` to `importer`, at load time |
| Message type | `(python.variable \| python.function \| python.class \| python.module)*` |

The model:

| Record | Field | Value |
|---|---|---|
| Port on B (`exports`, produces, role exporter) | `type` | `(python.symbol:b:x \| python.symbol:b:y \| python.symbol:b:z)*` |
| Port on A (`imports_b`, consumes, role importer) | `type` | absent, so ⊤: "I can receive anything" |
| Connection, stage 1 | `carries.provide` | `{ may = "(python.function \| python.class)*", basis = "open" }`: not decided, but not variables |
| Connection, stage 2 | `carries.provide` | `{ exact = "{python.symbol:b:x, python.symbol:b:z}" }` |

Checks at stage 2:

| Check | Result | Why |
|---|---|---|
| Within the protocol | yes | The Python pack knows from B's code that `x` and `z` are functions |
| ⊑ `type` of B's port | yes | Both are among the three exported symbols |
| ⊑ `type` of A's port | yes | It is ⊤ |
| Code | conforming, if A's code says `from b import x, z` | Importing `y` as well would be drift |

## 7. Open questions

1. **Is a single item a collection of one?** Today an item and a collection never overlap,
   which makes "a domain value ⊑ `(…)*`" a definite no. Matching a single item as a
   collection of one may turn out to be useful. Revisit once real usage data exists
   (flagged 2026-10-15).
2. **Does an absent port type mean "accepts anything" or "not known"?** As an interval it
   is `[⊥, ⊤]`: nothing is definitely accepted, so a flow into it grades as a *possible*
   mismatch, never *safe* (partial-knowledge §5). §6 above reads it as "accepts anything",
   which holds only for the upper bound. If every port without a type produced a
   possible mismatch, unannotated models would be noisy (P12). Options: keep `[⊥, ⊤]` and
   report possible mismatches into untyped ports quietly; or let an absent consumer type
   mean `[⊤, ⊤]`, so that saying nothing means "accepts anything". Found by the end-to-end
   test of §6 (`tests/test_import_example.py`, 2026-10-20).
