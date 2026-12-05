# Tollpedia — engineering guidance

Binding technology direction for this repo. Decisions are numbered `D<n>` so a milestone issue, a
commit message or a review comment can cite one instead of re-arguing it. Last revised 2026-12-05.

How to use it: before starting a roadmap item, read the decisions its milestone cites (each milestone
description on GitHub names its set). If an item genuinely needs to break a decision, say which
decision and why in the issue, and stop — do not silently diverge and leave the doc lying.

---

## The six non-negotiables

1. **One warehouse, one truth.** `file data/tollpedia.duckdb` is the only place a fact lives. Every view,
   aggregate, page and API response is derived from it. No second copy of a rate, a plaza or a count
   in a spreadsheet, a Markdown table or a JS constant.
2. **Every figure has a hash.** A number that cannot be traced to a row in `file data/sources.csv` plus a
   query in this repo does not ship. "Missing" is a valid, displayed state; an estimate is not.
3. **The pipeline is one-way and rerunnable.** fetch → parse → build → export → serve. Nothing writes
   backwards into an earlier stage, and `rm -rf web/ data/*.duckdb` followed by the README rebuild
   must reproduce the same public site.
4. **Deterministic or it did not happen.** Pinned input versions, stable sort orders, no wall-clock in
   a payload except a build timestamp, no network calls inside `file build_*.py`/`file export_web.py`.
5. **Static-first serving.** The site reads precomputed JSON from disk. Databases, ORMs, queues and
   background workers are not in the request path — with the single, bounded exception in D14.
6. **Every build is a version.** The whole dataset is content-addressed into one version that is
   surfaced on the site and re-checked by `file verify.py` (D23). No figure ships without one.

---

## Decisions

### Languages and runtime

**D1 — Python 3.12 for all data work; stdlib first.**
Collectors are plain scripts runnable one at a time, each printing row/month/sanity counts. Allowed
third-party packages: `duckdb`, `pdfplumber` (plus `pdfminer.six` transitively), `rapidfuzz` for name
matching — all three pinned in `file requirements.txt`. No pandas, no requests-wrapping frameworks, no
SQLAlchemy, no pydantic. If a script needs more than that, the design is wrong, not the library list.
Matching is data: a `rapidfuzz` version bump can move aliases, so a bump is a data change — re-run
the pipeline and read the alias diff in the commit, do not bump it casually.

**D2 — DuckDB is the compute engine and the store.**
DuckDB reads CSV/Parquet directly, so the "load" step is a `CREATE TABLE AS SELECT`, and a full
rebuild of 1.5K plazas and \~28K monthly facts takes seconds. Do not introduce Postgres, SQLite, or a
dataframe stack as the working store. Postgres enters only through D14, for writes, never for analysis.

**D3 — The schema outlives the code.**
`file schema/tollpedia.sql` is the contract; `file collectors/build_all.py` implements it. New tables arrive in
the schema file in the same commit as the code that fills them, including columns you are not yet able
to populate (see `debt`, `contract`, `complaint_period`). Empty columns are honest; missing tables
invite ad-hoc workarounds.

### Shape of the data

**D4 —** `plaza_id` **is permanent; identity is a crosswalk, not a rename.**
A plaza keeps its id forever, including synthetic ids (`900001+`) for names that appear only in IHMCL
reports. NETC codes live beside it in `netc_code` + `identity_method`. State, expressway and bridge
plazas get their ids from the same sequence when R3 lands. Never re-key a plaza because a better name
arrived — that breaks URLs, history and every diff.

**D5 — Long format for facts, wide format only at the edge.**
Monthly traffic/collections are rows (plaza × month × series). Rates are rows (plaza × class × trip).
The wide/JSON shape the map wants is produced by `file export_web.py`, never stored.

**D6 — Snapshots, not updates-in-place, for anything time-varying.**
Rates, coverage and concession register are append-only: a new snapshot adds rows with
`effective_from` / `as_of`. `rate` today is one snapshot (T2); R1 makes it a series. A correction is a
new row plus a `file verification.csv` note, not an `UPDATE`. The build that carries those rows is itself
versioned and immutable (D23), so a snapshot can always be retrieved as it was published.

**D7 — Registry codes are the join key across authorities.**
When a state adapter arrives (R3), it must resolve to an existing `netc_code` where one exists, and
declare a new `authority` + local id where none does. One plaza must never exist twice because two
agencies name it differently.

**D8 — Segments are the unit for the barrier-free future.**
MLFF (R6) charges distance, not a barrier. Before any per-km rate is displayed, a `segment` table
(road, from-chainage, to-chainage, plaza_ids it replaces) must exist, so a 2027 trip can still be
explained in 2025 terms.

### Serving

**D9 — zo.space Hono routes read** `web/` **JSON from disk.**
Pages and APIs stay thin: read a file, return it. No query logic in a route, no figure computed in
TypeScript that is not also computed in Python. If a payload needs a new shape, change
`file export_web.py` and regenerate; do not reshape in the handler.

**D10 — Every payload is a build artifact with a stamp and a budget.**
`file web/meta.json` carries `built` and the record counts. Budgets live as constants in `file verify.py`
(`PAYLOAD_BUDGETS`, `NEARBY_BUDGET`) and are checked on every run, so the doc and the gate cannot
drift: `/api/tollpedia/plazas` ≤ 1,500 KB, per-plaza `nearby/:id` ≤ 16 KB, police/quality/economy/
coverage ≤ 300 KB, meta/nh ≤ 64 KB. Today `file plazas.json` is 1,056 KB — 0.9 MB is already the most
expensive thing we serve, so **splitting plazas by state/NH is required work inside R3 before any
state plaza lands**, not a contingency. If a payload breaches budget, the fix is a new route, not a
bigger file.

**D11 — Nulls are explicit and rendered.**
Null coordinates, missing rates, register-only plazas: the JSON omits nothing and the UI states what
is unknown ("no coordinates held", "rate not collected"). Never `0` as a stand-in for unknown, and
never drop a record from a list because a field is null.

**D12 — The map is one layer stack, additive and toggleable.**
MapLibre + a public style; each overlay (plazas, police, later segments/state plazas) is its own
source and layer with a named toggle. No overlay may require another to be on. Police is station
points, not a jurisdiction polygon — the UI says so (D11).

**D13 — Offline is a data problem before it is a UI problem.**
R4's PWA target (&lt; 2 MB per 200 km corridor, works without tiles) is met by exporting corridor-scoped
JSON from the same warehouse (`file web/corridor/<nh>.json`), not by adding a client-side store. Vector
tiles are optional; the corridor payload is not.

**D14 — Neon only for writes, never for reading a figure.**
The static JSON pipeline cannot accept submissions, so R4's crowdsourced queue/lane reports and R5's
intake need a write path. Approved shape: **Neon Postgres as an append-only event log**
(`report(id, plaza_id, kind, observed_at, contributor_hash, payload, state)`), written through one
Hono API route with rate limiting, and read only by a `file collectors/pull_reports.py` job that applies
decay and the 3-independent-reports rule, then writes **into DuckDB as a T4 table**. Consequences:

- Verified numbers are still warehouse-only; a Neon outage degrades submissions, not the site.
- No user accounts. Contributor identity is a random client token hashed with a server secret.
- Every report carries `state ∈ {unverified, corroborated, rejected}`; only `corroborated` may be
  displayed as an observation, and it is always labelled unverified-derived.
- Reports expire (default 4 h for queue/lane) — the table is a queue, not an archive.
  This is the only place a database server is allowed. Do not reach for Neon for plazas, rates,
  traffic, coverage, or anything a build can produce.

**D15 — No scraping of ratings; links out instead.**
Google/Yelp/Booking/TripAdvisor ratings are never ingested (licence + fragility). "Cost and
experience" (R4) is inferred from brand and category, labelled as inference, or contributed through
D14. Reviews stay an outbound link.

### Sourcing and verification

**D16 — Tiers are structural, not decorative.**
T1 hashed government document · T2 RajmargYatra snapshot · T3 Overture · T4 our inference. A field's
tier is recorded in `file docs/PROVENANCE.md`, the UI shows the tier or the rubric penalty, and a T2-only
field cannot be presented as verified. R1 exists to remove T2 single-sourcing from rates.

**D17 — Discrepancies are published, not repaired.**
When the gazette rate and the API rate disagree, both rows stay and the difference appears as a
discrepancy list. Silent reconciliation destroys the audit trail that makes the project useful.

**D18 — `file verify.py` is the merge gate, and it grows with each milestone.**
Every invariant that has ever caught a bug stays. New stages add their own checks (row counts vs
input, class-sum vs total, id uniqueness, the D10 payload budgets, coverage-page consistency). Target: every
merge runs it; exit code 0 is required. A check whose meaning changes gets rewritten and noted, never
deleted quietly.

### Versioning

**D23 — All data is versioned, content-addressed, and immutable once published.**
Every build produces one dataset version: a sha256 over `name<TAB>sha256` lines for every warehouse
table (hashed logically, sorted rows — not DuckDB bytes), every committed `file data/clean/*.csv`, every
source manifest row (`file data/sources.csv`, `file data/verification.csv`), and every `file web/*.json` payload
(canonicalised JSON, volatile keys `built`/`history`/`previous` stripped). `file collectors/version_data.py`
writes the manifest to `file data/versions/<version>.json`, appends `file data/versions/INDEX.md`, and points
`file web/version.json` at it. Consequences:

- Two builds from the same inputs must produce the same version. A version change with no source
  change means a non-determinism bug, not a new dataset — find it before shipping.
- Manifests are committed, artifacts are not: the 22 MB DuckDB and 9 MB of `web/` stay gitignored, but
  anyone can prove a file they hold is the one we published. This is the audit trail (D22), not the data.
- The version is surfaced, never hidden: `/tollpedia` footer, `/tollpedia/coverage`, and
  `/api/tollpedia/version`. A figure without a version behind it is not shippable.
- `file verify.py` recomputes the version on every run and fails when `file web/version.json` disagrees with the
  artifacts, or when the manifest is missing from the repo. A pipeline change that forgets to re-run
  `file version_data.py` cannot merge.
- Never edit a published manifest. A correction is a new build with a new version; the old file stays
  so downstream consumers can diff against what they actually downloaded.

### Dependencies, builds, CI

**D19 — Pin everything that comes from outside.**
Overture release (`2026-11-18.0`), MapLibre (`4.7.1` via esm.sh), style URL, Python package versions
in a `file requirements.txt`. A floating `latest` is a future silent break in a data product.

**D20 — No new runtime dependencies on the site.**
zo.space's dependency set is fixed; page code uses React, `lucide-react`, and pinned `file esm.sh` imports
only. Routing for R4 is the exception that proves the rule: prefer a self-hosted OSRM/Valhalla
instance reached through one API route over a third-party routing SaaS, and cache route results in
the warehouse keyed by (origin, destination, class).

**D21 — GitHub Actions runs the offline half.**
CI must not need IHMCL, Overture or ocitwo. Required job (not yet present — the CI PR creates it):
`file verify.py` against a small committed fixture warehouse, parser unit tests against 2–3 page PDF
extracts in `tests/fixtures/`, and a lint pass for Python. Network-dependent collectors stay manual and documented; their output is checked by
D18 instead.

**D22 — Data licensing and attribution are code, not prose.**
ODbL (Overture/OSM) requires attribution: the coverage page and README carry it, and any export
(`zopub`, quarterly open-data release) ships a `NOTICE` **and** the build's `file data/versions/<version>.json`
manifest alongside the CSVs, so a download can be tied to a version (D23). Government documents are
re-published under their own terms — cite the issuing office and the document date, and never claim
an NHAI endorsement.

---

## Banned, with the reason

| Tempting | Why not |
| --- | --- |
| Pandas / GeoPandas | Pulls a second type system and memory model into a pipeline that already works in DuckDB. Use DuckDB spatial if geometry is needed. |
| A framework for collectors (Scrapy, Airflow, Prefect) | Nine scripts and a documented order; orchestration adds a failure mode with no payoff at this size. |
| Client-side aggregation | Two implementations of the same number is how a dashboard and a warehouse start disagreeing. |
| Postgres/Neon for read paths | Turns a 3-file static site into a service with an uptime budget and a bill. |
| Live scraping inside a page request | Unbounded latency, unverifiable output, and it breaks the reproducibility rule. |
| Imputing a missing rate/coordinate for map completeness | The rubric exists to make gaps visible; imputation defeats it. |
| Per-pump fuel price estimation | PPAC is state/district-level. Show the state rate on the date, labelled. |

---

## Milestone application

| Phase | Decisions that bite |
| --- | --- |
| R1 rates/complaints/fuel/advisories | D5, D6, D16–D18 (snapshots, tiers, discrepancy list); D10 (payload budget once rate history lands) |
| R2 concession/TOT/debt/maintenance | D3 (schema first), D6, D16–D17; D9 (money page stays a thin reader) |
| R3 state/expressway/bridge | D4, D7 (one identity, authority-qualified), D11 (nulls for partial states), D15/D19 |
| R4 traveller product | D12–D14 (map layers, offline export, Neon write boundary), D20 (routing self-hosted), D21 |
| R5 accountability loop | D6, D10, D16, D22 (open-data release + NOTICE), D23 (release ships its version manifest) |
| R6 GNSS/barrier-free | D8 (segments before per-km), D4 (ids survive) |

## Changing this document

Add a decision, don't rewrite one. If a decision is wrong, amend it in place and record what changed
in the commit message (`D14: narrow to append-only report log — verified figures still warehouse-only`).
A decision with no citation in code or a milestone is dead weight; prune it at the next revision.