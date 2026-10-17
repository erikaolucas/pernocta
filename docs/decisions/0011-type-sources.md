# ADR 0011: Type sources replace contract elements

**Status:** accepted (2026-10-15, project owner)
**Amends:**
- FOUNDING P10 and the glossary entry "Boundary artifact"
- [ADR 0009](0009-core-is-format-agnostic.md): the "contract format" plugin type becomes
  "type-source format"
- [ADR 0005](0005-directory-layout.md): adds `pernocta/types/`

## Context

A boundary artifact (an OpenAPI document, a `.proto` file, SQL DDL, a C header, an X-macro
manifest) used to be modelled as a `contract` element bound to its file. Ports then
pointed at it with `contract`, and a port holding a hand-written duplicate was marked
`copy = "hand"`.

Since the 2026-10-14 review, connections carry types (what actually crosses), and ports
declare what they can send and accept ([types.md](../spec/types.md)). The artifact's real
role is to be *where a type is defined*. Modelling it as an element added a record, a
binding and two port fields without adding meaning.

## Decision

1. **A type source is any file whose definitions types refer to.** A type expression
   references a definition as `<domain>:@<path>#<fragment>`. The domain plugin parses the
   file and resolves the fragment.
2. **There is no `contract` element kind, and ports have no `contract` or `copy` fields.**
   - A connection's `carries` references the definitions in the type source.
   - Each port's `sends` or `accepts` comes from its own code through its language plugin.
   - The ordinary type checks compare them. A hand-written duplicate is simply a second
     type source, and any mismatch is a graded finding.
3. **pernocta tracks which intervals reference which files**, so editing a type source
   re-checks exactly the connections and ports that depend on it. A missing file or
   fragment is a broken reference (D7).
4. **Type sources pernocta writes itself**, when the project has none (for example a JSON
   Schema describing an external API), live in `pernocta/types/`.
5. **A file can still be bound to an element** if someone wants it in diagrams. That is
   optional and carries no type meaning.

## Consequences

- **FOUNDING P10**, last clause, now reads: "cross-language connections are modelled
  explicitly through boundary artifacts (API schemas, protobuf, SQL schemas, queue
  topics, FFI declarations), which are first-class type sources: the types that
  connections carry are defined in them."
- **The FOUNDING glossary** defines a boundary artifact as "a type source that defines
  what crosses a cross-process or cross-language connection (OpenAPI, protobuf, …)".
- **The plugin type "contract format"** (ADR 0009) is a **type-source format**: it parses
  a file and resolves fragments into types in a domain.
- **ADR 0005's layout** gains `pernocta/types/`.
- **Phase 2's boundary extractors** read type sources; they don't create elements.
