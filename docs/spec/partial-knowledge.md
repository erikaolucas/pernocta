# Partial knowledge: declarations denote sets

> **Status: the principle is accepted** as FOUNDING P14
> ([ADR 0008](../decisions/0008-declarations-denote-sets.md), 2026-10-13). The
> representation below (intervals, domains, propagation, grades) is the working design,
> still draft. It can change without a new ADR as long as ADR 0008's rules hold.
>
> Examples I, J and K in [`examples/structure-profile/`](examples/structure-profile/)
> illustrate it. They are written in LikeC4, which is now historical syntax
> ([ADR 0002](../decisions/0002-structure-format.md)); the semantics are unaffected.

## 1. The principle

Every declaration in the structure layer chooses a **set of possible things**, not one
thing:

- Creating an element chooses a set of possible programs (or people, devices, services).
- Declaring a port chooses a set of possible endpoints: connection kinds and payload types.
- Declaring a connection chooses a set of possible connections: kinds and payload types.
- Following a template narrows these sets further: each image lies within its template's
  ([ADR 0017](../decisions/0017-templates.md)).

Rules:

- **PK1. Legitimacy is satisfiability.** A model is legitimate as long as at least one
  concrete system satisfies every declaration in it.
- **PK2. Defaults are the top set (⊤).** Saying nothing means "anything is possible". An
  element with no kinds is a `unit` of any kind; a port with no kinds may take part in any connection. This is what makes "never
  shoehorn" (structure-format SF3) precise: under-specifying is always legitimate. It
  holds for a record's fields. The list of records is closed: a connection no record
  declares is ruled out, at every level of the containment tree (FOUNDING P14,
  [ADR 0039](../decisions/0039-apis-as-types.md) §1).
- **PK3. Knowledge narrows sets.** Binding an element to real code, or to a documented
  external service, narrows its sets to what that implementation actually offers. Those
  narrowed sets then constrain every connection the element takes part in.
- **PK4. Perfect knowledge is singletons.** A fully known system has exactly one member in
  every set. During development, or when external parties are involved, some sets stay
  broad, and the tools still work with what is known.

The principle also gives existing pernocta ideas a precise meaning:

| Idea | Meaning under PK1–PK4 |
|---|---|
| Planned element (P9) | An element with no binding; its sets are only what has been declared |
| Implementation conforms to structure (P1) | The bound code's actual interface is a member of the declared set |
| Drift (P2) | The bound code's actual interface is *outside* the declared set |
| Absent kinds or type | ⊤ in their domains: nothing known |

## 2. Two levels of "set"

These are easy to conflate, and they need different handling:

| Level | Question | Example | Breadth means |
|---|---|---|---|
| **Value level** (ordinary types) | Which values can flow at run time? | A port's payload type `int \| null` | The system *really varies*: both kinds of value will occur |
| **Model level** (knowledge) | Which type, element or kind *is* it? | "The parser accepts some language over strings, not decided yet" | *We don't know* (or haven't decided); the real system is one member |

So a port's payload is a set of possible *types* (model level), each of which is a set of
*values* (value level). When everything is known, the model-level set is a singleton, but
that one type can still contain many values.

## 3. Representation: intervals of known lower and upper bounds

Arbitrary sets can't be represented: the set of all programs, or all types, has no finite
description, and most questions about them are undecidable. The proposal: never represent
sets of programs or types directly. Represent every model-level set as an **interval
between two descriptions** in a well-behaved domain:

```
[ must , may ]      with  must ⊆ may
```

- **may** (upper bound): everything it could be or produce. Nothing outside it is possible.
- **must** (lower bound): what it definitely is or produces, because it was documented,
  observed, or required.
- **Exact knowledge** is `must = may`. **No knowledge** is `[⊥, ⊤]`.

This construction is the "may/must" (modal) idea from partial models and modal transition
systems (§9). It works for any domain that provides:

| Operation | Purpose |
|---|---|
| `⊤`, `⊥` | Default, contradiction |
| `meet` (∩), `join` (∪) | Combine constraints |
| `leq` (⊆), **three-valued**: yes / no / unknown | Inclusion checks |
| `is_empty`, three-valued | Satisfiability |
| `witness(a, b)` | A member of `a` not in `b`, for explanations |
| `atoms(a)` (optional) | Split a value into single members, so unions can be decided member by member |
| `implements(a, name)` | Whether a value belongs to an abstract type (types.md §3) |

Domains come from **packs** (P11, [ADR 0009](../decisions/0009-core-is-format-agnostic.md), [ADR 0014](../decisions/0014-packs.md)). The
core ships only generic ones: finite posets, and intervals over any totally ordered key.
Every domain tied to a technology (JSON, regular languages, a language's type system, a
version scheme) comes from a pack. A domain answers `unknown` when a question is undecidable for
it, and the checker treats `unknown` like "possible" (§5), giving the reason.

### 3.1 Initial domains

The first two are generic machinery in the core, filled with names from records; the
rest come from packs.

| Domain | Representation | Inclusion decidable? |
|---|---|---|
| Element kinds, connection kinds | Sets of kind names, closed upwards through the kind hierarchies (`refines`, `includes`), closed world ([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §2) | yes, unknown only where a kind's pack is unavailable |
| Payload types | Type expressions over the domains below ([types.md](types.md)) | sound but incomplete: unknown where the rules can't decide |
| JSON payloads | A JSON Schema subset: types, `null`, unions, enums, numeric ranges, records (required/optional, open/closed), arrays | yes for the subset; full JSON Schema needs a tool such as `jsonsubschema` |
| Strings | Regular languages (from regexes) | yes |
| Strings | Context-free grammars (EBNF) | **no**: membership yes, inclusion no, so the answer is `unknown` |
| Numbers | Intervals | yes |
| Versions | Intervals over the order a pack's version scheme defines (SemVer, PEP 440, CalVer) | yes |
| Language-native types (Python, C) | Delegated to the language's type checker, or mapped to the JSON domain | depends |

### 3.2 Versions are sets

A version range is the plainest example of knowledge ambiguity, so it gets no special
mechanism, just a domain:

- **An element's implementation language:** `python>=3.10` means "some Python from 3.10
  on". Binding to code whose `pyproject.toml` says `requires-python = ">=3.12"` narrows it.
- **A template's own version,** such as a USGS exchange template at `semver:2.0.0`, says
  which version of an exchange it describes; it constrains nothing about its instances.
- **An external API:** "USGS FDSN event service 2.x". The service reports `2.8.1` today, so
  that is the observed lower bound (`must`).

Checks then follow the four grades. For example, a port that needs a feature from Python
3.12 connected to an element declared `python>=3.10` is a **possible mismatch**: 3.10 and
3.11 are in the set and lack the feature. Binding to a `>=3.12` project makes it safe.

A pack's version scheme parses versions, orders them, and says which ranges are
expressible. The core only handles intervals over that order.

### 3.3 What each concept denotes

| Concept | Denotes | Narrowed by |
|---|---|---|
| Element | Kinds interval × set of ports × bindings × per-kind `affected_by` relations. Programs are never represented, only constraints on what pernocta can observe of them (an abstraction, as in abstract interpretation) | Binding: extracted ports become exact |
| Port | Direction × kinds interval × one payload interval | Declarations; the binding's extracted signature; documentation or observation (external); its template's |
| Connection | Kinds interval × payload interval; the ports at each end | Its endpoints (§4) and its template connection ([ADR 0017](../decisions/0017-templates.md)) |
| Image of a template | What the record itself denotes, within what its template denotes | Its template: every interval lies within the template's (§4) |

### 3.4 Why breadth exists: `basis`

The same interval can mean different things for the user, so each broad declaration says
why it is broad:

| `basis` | Meaning | How a gap is reported |
|---|---|---|
| `open` | A design decision **we** haven't made yet; we will narrow it | Info, plus an *obligation* on whoever decides (§5) |
| `external` | Determined by someone outside our control; it may change without notice | Warning (risk) |
| *(none)* | Exact, or plain value-level variability | Per the grade (§5) |

For `external`, the bounds also record their source: `documented` (from a spec) and
`observed` (from recorded responses). Real APIs often differ from their docs, as the
quakelog samples show (§7.4).

## 4. Propagation

Connections create two kinds of constraint, and they propagate differently. Mixing them up
is the main way this design could go wrong.

**Equality constraints.** Where two declarations must denote the same thing, propagation
is symmetric: both `may` bounds narrow to their meet, and both `must` bounds widen to their
join. If the result has `must ⊄ may`, or an empty `may`, the model is **contradictory** (PK1
fails), and the checker reports the smallest set of declarations that conflict. (Protocols
and roles were the first such constraints; templates replaced them with containment,
[ADR 0017](../decisions/0017-templates.md).)

**Containment constraints: kinds and templates.** A connection's kinds must lie within each
port's (ADR 0015 §3), and every interval of a template's image within the template's
([ADR 0017](../decisions/0017-templates.md) §3). Kinds are closed world, so these are checked, and graded, like a flow: within
for every allowed value, for none (an error), or for some.

**Flow constraints: payloads.** Values flow from producer to consumer. This is
subset-compatibility, not equality, so it is **checked, not unified** (§5). It doesn't
narrow either side. It can produce **obligations**: derived bounds that a pending `open`
decision has to respect.

Rules:

- **PR1. Derived bounds are never written back** into the model files (P2). They are shown
  as inferred, with the declarations they came from.
- **PR2. Propagation is monotone.** It only narrows `may` and widens `must`, so on
  finite-height domains it reaches a fixed point. Infinite domains need widening or an
  iteration cap, as in abstract interpretation.
- **PR3. Flow through an element is not assumed.** A set arriving at one port of an element
  says nothing about what leaves another port, unless the element declares a transfer
  (for example a validator, whose output is narrower than its input). The default is ⊤.
  Since [ADR 0013](../decisions/0013-ports-parents-isolation.md),
  [ADR 0015](../decisions/0015-kinds-graphs-invariants.md) and
  [ADR 0018](../decisions/0018-affected-by-lists-are-exact.md), which inputs affect an
  output is declared, per connection kind, in the output port's `affected_by.<kind>`
  lists: a written list is exact, and an absent one, the default, says nothing (any of the
  inputs and `unmodelled`). In templates, lists are upper bounds. Declaring how *types* transform
  through an element is still future work.

## 5. Checking a flow: four grades

A connection states what it actually carries, in its own `type`
([types.md](types.md) T-2, [ADR 0016](../decisions/0016-connections-describe-themselves.md)).
The grades below are applied between the connection's type and each of its ports
(types.md §4). When the connection's type is absent, the effective type is derived from
its template connection and its producing port (types.md §1), as written here for a producer P and a
consumer C:

| Grade | Condition | Meaning | Default report |
|---|---|---|---|
| **Safe** | `may(P) ⊆ must(C)` | Everything P could send, C definitely accepts | none |
| **Possible mismatch** | otherwise, and `must(P) ⊆ may(C)` | Some *possible* values may be rejected | info if the gap is due to `basis open` (an obligation), warning if `external`; with witnesses |
| **Known mismatch** | `must(P) ⊄ may(C)`, but `may(P) ∩ may(C) ≠ ∅` | Values that P *definitely* sends will be rejected, but some runs work | warning or error (configurable); with witnesses |
| **Impossible** | `may(P) ∩ may(C) = ∅` | No value can ever pass. The model is illegitimate (PK1) | error |

`unknown` from a domain is graded as **possible mismatch**, with the reason "undecidable
in domain X".

**Handled rejection.** If the exchange answers this connection with a reply whose type
includes a rejection (an error response, an exception, a validation failure, typically an
abstract `messaging.error`), values outside C's accepted set lead there. That is a
legitimate outcome, so the grade drops to info. Validation at a
boundary (for example pydantic) is the standard real-world way to narrow a set on purpose.

## 6. Ports are always explicit

- **PT1.** Every connection attaches to ports. There are no implicit ports.
- **PT2. The most general port** has kinds and type absent: anything is
  possible. It can be connected to anything without a check failing, but flows into it
  are possible mismatches until it is given a type (types.md T-11). A port that is known to
  accept anything says `type = { exact = "any" }`.
- **PT3. Fresh per connection, written out.** If a user connects two elements without
  naming ports, pernocta creates a *new* general port at each end and writes it into the
  files. There is no shorthand: the loader only accepts fully written-out ports
  ([ADR 0010](../decisions/0010-tool-written-model-files.md)). Two connections sharing one
  general port would assert that they use the same endpoint, which is a real constraint.
  Merging ports is an explicit act, like unifying two type variables.
- **PT4. Binding narrows ports.** When an element is bound, its ports are matched to the
  extracted interface. A general port that matches nothing real becomes a finding (the
  connection names an endpoint the code doesn't have).

Example K is the unconstrained case: two units, two general ports, and a connection with
nothing declared. It is legitimate, says as little as possible, and every check on it is a
possible mismatch.

## 7. Worked examples

### 7.1 Calculator: an open decision (example I)

| Stage | UI sends | Parser accepts | Grade |
|---|---|---|---|
| 1. Grammar undecided | `str` (exact) | `basis open`: `[⊥, str]` | **Possible mismatch, info.** Obligation: the grammar you choose must accept every string the UI can send, or the UI must narrow its output, or the protocol needs a rejection path |
| 2. Grammar chosen as a regex R | `str` | `R` (exact) | **Known mismatch.** Witness: `"hello"`. Either add input validation in the UI (narrow its port to R) or let the reply carry a `ParseError` (handled rejection, info) |
| 2b. Rejection added | `str` | `R`, with `ParseError` in the reply's type | **Info** (handled rejection) |
| 3. Grammar becomes context-free (EBNF) and the UI validates with regex R′ | `R′` | `L(G)` | **Possible mismatch, "undecidable"**: inclusion of a regular language in a context-free one is undecidable. The checker can sample R′ and test membership in G |

### 7.2 External service, partly known (example J)

The service returns `{result: …}`. Its docs say `number | string | null`; recorded
responses show numbers (some non-integral) and nulls. The handler expects `{result: int}`.

- `may(P) = {result: number | string | null}`, `must(P) = {result: number | null}`.
- `may(C) = must(C) = {result: int}`.
- `must(P) ⊄ may(C)`: null and 2.5 are observed and are not `int`. Integers do overlap, so
  the grade is **known mismatch**, not impossible. The diagram is legitimate and flagged:
  - known witnesses: `null`, `2.5` (observed)
  - possible witness: `"N/A"` (documented only)
  - `basis external`: the service may change, so even a safe grade today would carry a
    "re-check when its type source changes" note.

### 7.3 Crossing domains

The service speaks JSON; the handler is Python. Sets have to be compared in one domain,
and the **decoder defines the mapping**. JSON `number` decodes to Python `int | float`. A
handler annotated `float` accepts `int` under Python's typing rules, but
`isinstance(x, float)` rejects it. The template or type source must name the decoding (for
example "stdlib `json`", "pydantic model X") for the check to be meaningful.

### 7.4 Real data: USGS earthquakes (the quakelog project)

From 274 events fetched on 2026-10-13:

| Field | Observed |
|---|---|
| `mag` | always numeric, JSON int or float |
| depth (`coordinates[2]`) | int or float; can be negative |
| `felt`, `cdi`, `mmi`, `alert` | null in most events |
| `tz` | always null |
| `type` | open set: `earthquake`, `explosion`, `quarry blast`, … |

Each of these becomes a payload declaration with documented and observed bounds. For
example, `type` is an *open* enum: `must` holds the observed values, `may` is `str`.

## 8. Rationale and costs

**Value.** It lets pernocta be useful while knowledge is partial, which is the normal state
during development (P9), and it gives drift, planned and incomplete precise meanings
instead of ad hoc rules. Uncertainty becomes visible and graded instead of being either
hidden or treated as an error.

**Costs and risks.**

- Complexity, both for the checker and in explanations. Mitigations: users never write
  intervals or sets explicitly; they write ordinary declarations, and the defaults are ⊤.
  Every finding carries witnesses and the conflicting declarations.
- Decidability limits: handled by three-valued answers.
- Ceremony (P12): only `basis` and the occasional `must`/`may` bound are new syntax.

**Cost of adding it later.** The *semantics* are cheap to adopt now and expensive to
retrofit:

- What a missing attribute means (⊤ or "error")
- Whether checks are two-valued or graded
- Whether ports are explicit
- Whether names (kinds, types) are flat or a lattice

These choices are baked into every check, every finding severity, CI gates, and models
already sitting in users' repositories. Changing them later changes the meaning of existing
files. The *domains*, by contrast, are easy to add later if the domain interface (§3)
exists from the start.

**Recommendation:** adopt PK1–PK4, PT1–PT4, intervals and the four grades now. Ship the MVP
with the finite domains (kinds) and the JSON subset; add regular
languages, grammars and language-native type domains later. (Adopted: the four grades,
intervals and the finite domains are implemented in `src/pernocta/sets/`; domains tied to a
technology come from packs.)

## 9. Prior art

| Work | Relevance |
|---|---|
| Partial models (Famelis, Salay and Chechik, ICSE 2012) | Models standing for sets of concrete models; may/must reasoning about uncertainty |
| Modal transition systems (Larsen and Thomsen, 1988) | may/must as lower and upper bounds |
| Abstract interpretation (Cousot and Cousot, 1977) | Abstract domains, ⊤/⊥, meet/join, widening |
| Gradual typing (Siek and Taha, 2006); TypeScript `unknown` vs `any` | ⊤ as the default, consistency vs subtyping |
| Refinement calculus | A specification as the set of implementations that refine it |
| Alloy | Models as constraints, checked by finding instances |
| `jsonsubschema` (Habib et al., ISSTA 2021) | Inclusion checking for JSON Schema |
| Constraint propagation (arc consistency) | Narrowing domains to a fixed point |

## 10. Open questions

1. ~~Syntax for payload sets~~ **Decided:** type expressions, with named types and type
   sources ([types.md](types.md), ADR 0011).
2. ~~Shorthand~~ **Decided: no shorthand** (ADR 0010).
3. **Transfers through elements (PR3).** Should elements be able to declare how input sets
   map to output sets (validators, decoders, pass-throughs)? That would extend payload
   checks across chains such as service → client → handler.
4. **Severity of known mismatch.** Warning or error by default?
5. **Observed bounds.** Where do recorded samples live (test fixtures?), and how does pernocta
   learn `must` bounds from them?
