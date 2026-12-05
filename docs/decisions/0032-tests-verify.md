# ADR 0032: Tests verify requirements, elements, connections and invariants

**Status:** accepted (2026-11-10, project owner). **Sequenced after**
[ADR 0028](0028-mcp-server-first.md) to [ADR 0031](0031-measurement-before-features.md):
implemented when the friction log records the first requirement a person wanted a test
linked to, and not before.
**Amended:** 2026-11-20 by [ADR 0036](0036-vocabulary.md): its findings are D11 and D12,
since D10 became forbidden dependency (ADR 0030, amended 2026-11-17).

## Context

FOUNDING §2 lists `verifies` (test → requirement or element) among the links, and nothing
implements it. The structure layer leans on data flow, which is why test-driven,
behaviour-driven and acceptance-test-driven work finds no footing: a test is not a data
path, it is evidence that a declaration holds. Agents working from acceptance criteria need
that evidence more than people do: it is how they know they are done.

## Decision

1. **Tests are elements.** A `testing` pack provides the element kind `test` with an
   attribute `level` (`unit`, `integration`, `acceptance`, `contract`, `property`,
   `architecture`). A test element binds to test code like any element, so D1 and D4 apply.
2. **`verifies` is a field on elements,** parallel to `satisfies`: a set of references to
   a requirement (`R-…`), a requirement section (`R-…#slug`), an element, a connection or
   an invariant. Reverse links are written into requirements as `satisfies` already are
   (record-format §7).
3. **Results are ingested, not computed.** `pernocta verify --junit <file>` reads JUnit
   XML, which pytest, vitest and jest emit, maps test IDs to test elements through the
   language pack's canonical names, and stores the latest outcome per test in
   `pernocta/.cache/`, derived and uncommitted. Verification is then graded (P14):
   *verified* (every verifying test passed in the latest run), *failing*, *unverified*
   (no test), or *stale* (the test or the code it verifies changed after the run).
4. **Coverage findings:** D11, a requirement or section no test verifies (info); D12, a
   test element that verifies nothing (info).
5. **`context_for_change`** (ADR 0028 §2) includes the verifying tests and their state, so
   an agent runs them first.
6. **Gherkin later:** a `gherkin` pack reads feature files as requirements with scenarios
   as sections, and binds steps to step definitions. Spec-driven-development files
   (`specs/*/spec.md` and the like) can be pointed at from a requirement's front matter as
   its `source`, read-only, so teams keep their format.

## Consequences

- `packs/testing/`; record-format: `verifies`, D11, D12; cli `verify`; the reverse-link
  writer extended.
- **Measured by** (ADR 0031): requirements with a verifying test as a share of accepted
  requirements on quakelog and pernocta, and whether agents run the verifying tests before
  editing when the context lists them.
