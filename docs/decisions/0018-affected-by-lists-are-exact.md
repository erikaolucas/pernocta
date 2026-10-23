# ADR 0018: `affected_by` lists are exact in the model; templates bound them

**Status:** accepted (2026-10-22, project owner).
**Amends:**
- [ADR 0013](0013-ports-parents-isolation.md) §3: a written list is exact, not an upper bound
- [ADR 0015](0015-kinds-graphs-invariants.md) §5 and §6: what an absent list means, and when
  a path through an element is definite
- [ADR 0017](0017-templates.md) §5: G7 can be an error

## Context

ADR 0013 §3 made `affected_by` lists upper bounds: an output "may be affected" by the
inputs it lists. ADR 0015 §6 then said an invariant is violated "with definite edges and
lists", and ADR 0017 §5 read that as needing definite dependency information that lists
didn't give. The two readings disagree. Under the upper-bound reading, a path through an
element is only ever possible: an invariant can be definitely violated only by a
connection running straight from `from` to `to`, and a `no_cycle` invariant never.

The intent behind the lists was the other reading: a list says what an output depends on.
A template is different: it describes many instances, so what it lists is what its
instances may depend on, at most.

## Decision

### 1. In the model, a written list is exact

`affected_by.<kind> = [...]` on an output says that, along that kind, the output is
affected by **exactly** the inputs it lists, and by `unmodelled` if it lists it.

- `[]` is a constant output, as before.
- An output whose list doesn't include `unmodelled` is a deterministic function of exactly
  its listed inputs.
- **An absent list says nothing:** the output is affected by some subset of the element's
  inputs and `unmodelled`, the interval `[∅, every input + unmodelled]`. It stays the
  default, and noisy, as absent types and kinds are.
- Lists for kinds that refine *k* count for *k*, as before (ADR 0015 §5): an output
  affected by an input along `concurrency.interrupt` is affected by it along `trigger`.
- A list on a parent's own port (S9) is exact too: a claim no code backs yet.

### 2. In templates, a list is an upper bound

A template's list says what its images' outputs may be affected by, at most, which is the
rule ADR 0017 §5 already states: an image's relation lies within its template's, the
template's `unmodelled` admitting inputs that image nothing. Inside a template context,
lists are upper bounds throughout, so a template's own invariants are only ever possibly
violated through its elements, and, being general on purpose, report nothing (ADR 0017
§1).

### 3. What becomes definite

| Check | Definite (error) | Possible (warning) |
|---|---|---|
| Invariants (G10) | a path whose connections are all definite edges of the kind, and whose every step through an element follows a written list entry | a path using a possible edge or an absent list |
| `affected_by` against a template (G7) | an image's written list naming an input its template doesn't allow | an image's absent list, which may name more |

So a `no_cycle` invariant can now be definitely violated, and a `no_path` invariant through
any number of elements.

**Parents' relations are composed from both.** Along a parent's internal connections, a
path made of definite edges and written list entries gives a definite part of the
parent's relation; any other path gives a possible part. The parent's relation is the
interval between the two.

### 4. Not adopted now

- **A lower side for lists** (`affected_by.<kind> = { must = [...], may = [...] }`), like
  every other interval. It would let a list say "at least these, at most those". There is
  no need for it yet; it would extend this decision rather than replace it.
- **Missing images as the bottom of their template.** A template is an upper bound on its
  instances in other ways too. An absent connection is like a connection of no kinds that
  carries `nothing`; it would lie within a template connection whose lower bounds are
  empty, though not within one that requires kinds or a type (`must`). The same may hold
  for elements and ports. Treating missing images that way is elegant, but a missing
  image more likely means the template is being misused, so M2 stays a warning for now.

## Consequences

- **record-format revision 9:** §3.2 (`affected_by`: exact when written, unknown when
  absent), §3.8 (how invariants are graded), §3.9 (parents' composed relations), and §6
  (G7 and G10). The file format itself doesn't change.
- **Code:** `Model.affects` composes a definite and a possible relation; the invariant
  checker marks steps through elements definite where a written list entry takes them; G7
  is an error for written lists.
- **Checking code against the model** (a later slice) can now find drift both ways: an
  input the code uses that the list leaves out, and a listed input the code never uses.
- partial-knowledge PR3 and ADR 0013 §3's "Lists are upper bounds" are read through this
  ADR.
