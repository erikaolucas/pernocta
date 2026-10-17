# Choosing Test Repositories

Test repositories are the project's main instrument. Phase 1 models them by hand to
validate the file formats. Phase 2 uses those hand models as golden fixtures and
replays the repos' git history to measure drift noise. The month-six gate (see
[FOUNDING.md](FOUNDING.md) §5) is judged on them. Choose them as a **portfolio**, with
each repo covering a specific role, rather than picking a few popular projects.

## Selection criteria

**Hard requirements for every repo**

- **Permissive licence** (MIT, Apache-2.0, BSD). Hand models, fixtures and benchmark
  results derived from the repo should be publishable.
- **Real history**: at least 1–2 years of commits with several contributors and a
  steady stream of small changes. History replay is the best way to measure whether
  the structure survives ordinary development.
- **Builds and tests locally** in under ~10 minutes. Precise indexers (SCIP) need a
  working build environment, and `verifies` links need runnable tests.
- **Mainstream build tooling.** Avoid Bazel, Buck, custom code generators and heavy
  macro or template metaprogramming in the first round. They test the indexer, not the
  model.

**Properties to spread across the portfolio**

| Property | Why it matters |
|---|---|
| Size: small (2–10k LOC), medium (20–100k), one large (>300k) | Small for fast hand modelling; medium for realism; large only to test scale and layout |
| Language with a mature SCIP indexer (TypeScript, Python, Java/Kotlin, Go, Rust) | Precise cross-file symbols from day one |
| A genuine multi-language boundary (OpenAPI, gRPC/protobuf, SQL) | Tests P10 and boundary artifacts |
| Good existing docs, ADRs or architecture diagrams | Ground truth to compare against, and input for requirement inference in Phase 3 |
| Poor or no docs | The realistic import case |
| CI on GitHub Actions, issues in GitHub or Jira | Exercises guided integration (P5) |
| A repo you actively develop | Dogfooding; the only way to judge maintenance burden honestly |

## Recommended portfolio (5 repos)

| Role | Profile | Candidates to evaluate |
|---|---|---|
| **A. Fixture** | Tiny (1–3k LOC), written by the team, with complete hand-made ground truth, deliberately including planned, orphaned and unmapped parts | Write it yourselves in Phase 1 |
| **B. Primary** | Single language, 20–60k LOC, decent tests, some docs | A Python or TypeScript library such as `encode/httpx` |
| **C. Boundary** | Two or more languages joined by an explicit contract | `fastapi/full-stack-fastapi-template` (Python + TypeScript via OpenAPI); `GoogleCloudPlatform/microservices-demo` (several languages via gRPC) |
| **D. Owned** | A repo someone on the team develops week to week, ideally with agents | Your own project; from Phase 2 onward, pernocta itself |
| **E. Scale** | >300k LOC, used only for performance and graph layout | Pick in Phase 2 once the engine exists |

The candidates are starting points. Check licence, activity, build health and indexer
support before committing to any of them.

## How to evaluate a candidate (≈1 hour each)

1. Clone it, build it and run the tests. Drop it if this takes more than an hour.
2. Run the relevant SCIP indexer and confirm it produces an index without errors.
3. Read the README and docs for 15 minutes, then sketch the top-level structure on
   paper. If you can't sketch it, the repo is either too big for role B or a good
   candidate for the poorly documented case.
4. Skim `git log --stat` for the last 3 months: how many commits touch structure (new
   modules, moved files, new dependencies) versus implementation only? A mix of both
   is ideal for replay.
5. Record the result in `docs/test-repos/<name>.md` (role, licence, LOC, languages,
   indexer status, notes).

## What to record during hand modelling (Phase 1)

For each repo, log **time spent**, **number of requirements and elements**, **places
where the format couldn't express something**, and **ambiguous decisions**. These
logs are Phase 1's main output and the baseline that Phase 3's LLM-assisted import has
to beat.

## Pitfalls

- **Choosing only famous, very large repos.** You can't hand-model them, so you have
  no ground truth.
- **Choosing only your own code.** You already know the architecture, so you won't
  notice where the model fails to explain it.
- **Pinning to HEAD.** Pin each repo to a commit (a git submodule or a recorded SHA) so
  that fixtures stay reproducible. Advance the pin deliberately when refreshing
  fixtures.
- **Ignoring integration surface.** A repo with no CI, no issue tracker and no API
  contract can't test the guided-integration flow.
