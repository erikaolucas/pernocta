# ADR 0036: One glossary, standard names, and one meaning per code

**Status:** accepted (2026-11-20, project owner).
**Amends:** FOUNDING §2 (connections, not relations: `connects` for `relates`) and §7 (a
pointer to the glossary); structure-format §1 (principles SF1–SF4), §4.2 and §7;
partial-knowledge §1 (rules PK1–PK4); record-format §6 (D3's name);
[ADR 0032](0032-tests-verify.md) (its findings are D11 and D12); CLAUDE.md's conventions.
**Asked for by:** the project owner, 2026-11-18: "I often have trouble knowing the
definition of codes (e.g. K3)", and a formal glossary to keep to. The four decisions in
§3 and §5 were taken on 2026-11-20.

## Context

pernocta's documents cite many codes, and some meant two things:

- **K1 to K4** were partial-knowledge's rules ("knowledge narrows sets" was K3) and also
  findings (finding K3 is a name from a pack its user doesn't declare).
- **S1 to S4** were structure-format's principles and also findings.
- **D10** was given twice: by ADR 0032 (accepted, not implemented) to a requirement that no
  test verifies, and by ADR 0030's amendment of 2026-11-17 to a forbidden dependency, which
  is implemented.

Some terms had drifted too:

- **Relation** named an edge between elements in some places (D3's name, FOUNDING §2's
  `relates`), and an element's input–output relation in others (record-format §3.9, and
  the code's `Relation`).
- **Family** was used loosely (structure-format §7). Acme uses it for a whole
  architectural style.
- **Multiplicity** meant running copies in structure-format §4.2. UML uses it for how many
  parts a structure has, which is the sense templates need
  ([ADR 0037](0037-templates-for-architectures.md)).
- **FOUNDING §7** kept a glossary of nine terms of its own.

Most of pernocta's terms already have standard names: sort, abstract domain, must and may,
lifting, drift, conformance, view. The literature is easier to use when the glossary says
so. [docs/glossary.md](../glossary.md), written on 2026-11-18, gathers every term and code
in one place.

## Decision

1. **One glossary.** docs/glossary.md defines every term and every code, with one meaning
   each, and FOUNDING §7 points to it. A change that adds or changes a term or a code
   changes the glossary in the same commit. Specs and ADRs stay normative: where the
   glossary differs from them, it is corrected. A test checks its table of findings
   against record-format §6.
2. **Standard names beside pernocta's.** An entry gives the established name, with a
   source, where one exists. pernocta's documents keep pernocta's terms. Names from
   category theory appear only in the glossary's notes.
3. **No code has two meanings.**
   - structure-format's principles S1–S4 become **SF1–SF4**, and partial-knowledge's rules
     K1–K4 become **PK1–PK4**, beside its PR and PT rules.
   - ADR 0032's findings become **D11 and D12**.
   - A new code takes the next free number of its prefix. Codes that a proposed ADR plans
     are reserved in the glossary (§3.7) when the ADR is proposed.
   - A retired or renamed code is never reused, and stays listed.
4. **Citing.** A bare code is a finding: `D10`. A rule is cited by its own prefix where no
   finding shares it (`PK3`, `SF3`, `P14`), and otherwise with its document
   (`types T-4`, `record-format C5`). Wherever a code is cited, in documents and in
   conversation, its meaning is given with it: "D10, a forbidden dependency".
5. **Terms:**
   - **Connection** is an edge between elements. **Relation** is used only in its
     mathematical sense, as in an element's input–output relation. D3 becomes *unsupported
     connection*, and FOUNDING §2's `relates` becomes `connects`.
   - **Multiplicity** (UML) is how many images a template record may have in one instance
     (ADR 0037). Running copies of one element are **replicas**, an attribute. *Family* is
     not a pernocta term.
   - **Level** (Parnas 1978) is an element's place in the order of one kind's graph, at
     one cut of the containment tree ([ADR 0038](0038-init-as-pattern-matching.md)).
     **Layer** stays ADR 0034's: a parent whose children are slices.
   - Reflexion models' **divergence**, **absence** and **convergence** (Murphy, Notkin and
     Sullivan 1995) may be used to explain D2, D3 and the edges both graphs share. The
     findings keep their names.
6. **Not renamed:** terms that are already standard, and names in the API. The field
   `relation` in `context_for_change`'s invariants is a relation in the mathematical sense,
   between an invariant and an element; renaming it would change the core API
   ([ADR 0035](0035-versions.md)).

## Consequences

- **Renamed wherever cited:** structure-format, partial-knowledge, record-format, types,
  the phase 2 plan's table of findings, the docstrings of `check/edges.py` and
  `sets/bounds.py`, CLAUDE.md, the research note on architecture patterns, and the labels
  in ADRs 0008, 0020, 0030 and 0031. ADR 0032 gains an amendment line. Friction-log
  entries are history and keep the old names; the glossary lists those (§3.7).
- **Fixed on the way:** record-format §3.1, structure-format §4.2, §4.4, §6 and §7.2, and
  types T-1 still described a dependency as a `data` connection from the provider to the
  dependant, which ADR 0030's `requires` replaced. Modelling what an import carries as a
  `data` connection, as record-format §4's example does, stays valid beside it. types §4
  still called an uncovered extracted dependency info, where D2 is a warning.
- **Measured by** (ADR 0031): friction-log entries in which someone, a person or an agent,
  couldn't tell what a code or term meant, or used one in a sense the glossary doesn't
  give. The aim is none a month after this ADR. The test catches the glossary falling
  behind record-format §6.
