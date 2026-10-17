# quakelog: portfolio project plan

> **Status: scaffolded (2026-10-13).** The code skeleton is in [`repo/`](repo/): `init` works,
> 9 tests pass, and pyright (strict) and ruff are clean. `fetch` is stubbed. No git yet, by decision.

A small Python tool that fetches earthquake events from the USGS public API and keeps them
in a local SQLite database. It is pernocta's first project built **forward**, from
requirements to structure to code, instead of extracted from an existing codebase
([structure-format.md D-10](../../docs/spec/structure-format.md#0-decisions-so-far)).

## 1. Why this project

| pernocta question | How quakelog exercises it |
|---|---|
| Can requirements and structure be written *before* code and stay useful? | Built in that order, with friction logged |
| Set semantics ([partial-knowledge.md](../../docs/spec/partial-knowledge.md)) | A real external API whose payloads are only partly known: nullable fields, open enums, documented vs observed values |
| Protocols and contracts | HTTP + JSON from outside; SQL DDL inside; Python calls between components; a CLI for the person |
| Open decisions as sets (`basis open`) | Deleted upstream events: what to do with them is genuinely undecided (§4) |
| A mature SCIP indexer | Python, via scip-python |
| Fixture role A ([test-repos.md](../../docs/test-repos.md)) | Tiny, owned, complete ground truth, with planned, orphaned and unmapped parts added on purpose |

## 2. What it does (MVP)

```sh
quakelog init                                   # create the database
quakelog fetch --start 2026-10-01 --end 2026-10-08 [--min-mag 2.5]
quakelog runs                                   # list past fetch runs
```

`fetch` downloads every event in the window, splitting the query when needed, and
**upserts** events into SQLite. A newer `updated` timestamp replaces the stored copy.
Each run is recorded with its window, counts and outcome.

## 3. The API (checked 2026-10-13)

USGS FDSN Event Web Service, `https://earthquake.usgs.gov/fdsnws/event/1/` (service version
2.8.1). No API key. USGS data are generally public domain; confirm the statement on their
site before publishing fixtures.

| Behaviour | Observed |
|---|---|
| `query?format=geojson&…` | 200, `application/json`, a GeoJSON FeatureCollection with `metadata` (`count`, `generated`, `api`, …) |
| Empty window | **200** with zero features (not 204) |
| Bad parameter | **400**, `text/plain` error page |
| Too-large query (2000–2026, no filter) | **504**, an HTML page from the gateway, not the API's own error |
| `count?format=geojson&…` | `{"count": N, "maxAllowed": 20000}` |
| `limit` / `offset` | Work; `limit` above 20000 is rejected with 400 |
| `updatedafter=` | Works: only events updated since a time (incremental sync) |
| `includedeleted=true` | Adds events with `status: deleted` (23 of 2152 in one week); their `title` has an empty place, e.g. `"M 0.4 - "` |

Field variability across 274 events (one day of feed plus one day of query):

| Field | Observed |
|---|---|
| `mag` | JSON int or float, never null in the sample |
| depth (`coordinates[2]`) | int or float; can be negative (down to −3.19) |
| `felt`, `cdi`, `mmi`, `alert` | Null in most events; `alert` seen as `green` |
| `tz` | Always null |
| `type` | `earthquake`, `explosion`, `quarry blast`: an open set |
| `status` | `automatic`, `reviewed` (plus `deleted` with `includedeleted`) |
| `ids` | A comma-wrapped string, e.g. `,nc75448966,` |
| `time`, `updated` | Epoch milliseconds (int) |

The response-status set `{200 JSON, 400 text, 504 HTML}` is itself a good set-semantics
example: the HTTP contract is broader than the API's own documentation suggests.

Recorded samples (saved as test fixtures when the repo is created) are the first
*observed* bounds.

## 4. Draft model (to write properly in `repo/pernocta/` first)

### Requirements (first list)

| # | Requirement | Note |
|---|---|---|
| 1 | Fetch all events in a time window into a local database | |
| 2 | Fetching is idempotent; an event updated upstream replaces the stored copy | Key: event `id`; compare `updated` |
| 3 | Large windows are split so no query exceeds the API limit or times out | Use `count`, then bisect the window |
| 4 | A failed run leaves the database unchanged | One transaction per run |
| 5 | Every run is recorded: window, filters, counts, outcome | |
| 6 | Missing values are stored as NULL, never coerced | `felt`, `cdi`, `mmi`, `alert`, … |
| 7 | Unknown event types are kept | `type` is an open set |
| 8 | What happens to events deleted upstream | **Open decision**: mark, remove, or ignore |
| 9 | Be polite to the API: sequential requests, an identifying User-Agent, backoff on 5xx | |
| 10 | Incremental sync with `updatedafter` | Planned |
| 11 | Runs on a schedule | Planned (no code; deliberately planned element) |

### Elements and ports

| Element | Kind | Ports (protocol, role) |
|---|---|---|
| Operator | actor | `shell` (`ui.cli`, user) |
| CLI | component | `commands` (`ui.cli`, interface); `run` (`call.python@>=3.12`, caller) |
| Sync | component | `run` (callee); `fetch`, `decode`, `write` (callers). Orchestrates one run; added at scaffolding, because the CLI shouldn't contain logic |
| Fetcher | component | `fetch` (callee); `api` (`http@1.1/tls@1.3`, client) |
| Decoder | component (validator) | `in` (raw GeoJSON); `out` (`Event` records, exact), with a rejection path |
| Event store | component (repository) | `write` (`call.python`, callee, accepts `Event`); `db` (`sql.sqlite@3`, client) |
| Database | store | `sql` (`sql.sqlite@3`, server); contract `schema.sql` |
| USGS event service | external | `query`, `count` (`http@1.1/tls@1.3`, server); contract: a hand-written JSON Schema of the GeoJSON format, with documented and observed bounds |
| Scheduler | component | Planned: cron or a systemd timer |

### Sets we expect to model

| Where | Set | Basis |
|---|---|---|
| `query` response status | `{200 JSON, 400 text, 5xx HTML}` | external |
| `properties.mag` | may: `number \| null` (assumed from docs, to verify); must: `number` (observed) | external |
| `properties.type` | may: `str`; must: the observed values | external |
| `properties.alert` | `"green" \| "yellow" \| "orange" \| "red" \| null` | external |
| Deleted-event handling | Store `write` behaviour for `status: deleted` | **open** (requirement 8) |
| Decoder → store | `Event` (exact), with rejected records counted in the run | none |

## 5. Technology

| Choice | Proposal | Why |
|---|---|---|
| Python | 3.12+ | Current, good typing |
| Project tool | uv | Fast, one tool for venv, lock file and running |
| HTTP | httpx (sync) | Clear API, easy to mock |
| Validation | pydantic v2 (to decide) | It is the boundary-narrowing mechanism, and exports JSON Schema, which is useful for protocol-format experiments (D-4). The alternative is stdlib dataclasses plus hand-written checks: no dependency, more code |
| Database | SQLite via stdlib `sqlite3` | No server; one file; transactions |
| Tests | pytest, with recorded API responses as fixtures | No network in tests |
| Static checks | pyright (strict), ruff | Types feed set checking; scip-python is built on pyright |
| Licence | MIT | Fixtures must be publishable |

Expected size: 500–1,000 LOC including tests.

## 6. Layout

```
portfolio/quakelog/
  PLAN.md                 # this file
  repo/                   # its own git repository
    pernocta/             # model lives in the repo (P3)
      pernocta.toml
      requirements/
      structure/
      protocols/          # USGS GeoJSON schema, schema.sql reference
    src/quakelog/
    tests/fixtures/       # recorded USGS responses
    pyproject.toml
    LICENSE
```

## 7. Workflow and milestones

Each milestone ends with a log entry: time spent, format friction, judgement calls.

| Milestone | Content |
|---|---|
| M0 Model | Requirements and structure written by hand, code-free. Every element unbound, so planned (P9) |
| M1 Walking skeleton | `init` and `fetch` for one small window; elements bound as code appears |
| M2 Robustness | Window splitting, transactions, error classes, run log, the deleted-events decision |
| M3 Drift exercises | Deliberate changes: a new field, a renamed function, an API behaviour change, an undeclared dependency. Record what pernocta *should* report |
| M4 Fixture | Pin the commit, write expected findings, add the planned scheduler, and keep one deliberately unmapped helper |

Code is written by an agent scoped to one element at a time, with that element's
requirements as acceptance criteria. This is the forward workflow from FOUNDING P1.

## 8. Decisions

| Question | Decision |
|---|---|
| Name | `quakelog` |
| Validation | pydantic v2, as recommended (not explicitly discussed; easy to swap, since only `decoder.py` uses it) |
| Git | Not yet (2026-10-13) |
| First step | Code scaffold now; the pernocta model is written once the core's writer exists (ADR 0010: structure files are written by pernocta) |

**Python and JSON reach pernocta only through plugins** (ADR 0009). quakelog is the first
real input for the `pernocta-python`, `pernocta-json`, `pernocta-http` and `pernocta-sql`
plugins ([core-architecture.md §3](../../docs/design/core-architecture.md#3-repository-and-package-layout)),
never for the core itself.

**Version ranges to model as sets:**

| Range | Source |
|---|---|
| Implementation language: Python `>=3.12` | `requires-python` in `pyproject.toml` |
| `httpx>=0.27`, `pydantic>=2.7` | Dependency ranges |
| The USGS service: "2.x", observed `2.8.1` | The `/version` endpoint gives the observed lower bound |
