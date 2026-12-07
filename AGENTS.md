# Tollpedia — agent notes

Consumer toll-transparency index for Indian national highways. Public face: zo.space `/tollpedia`. Roadmap: `docs/ROADMAP.md` (milestones R1–R6 on GitHub, one issue per work item, each with its gate). Plan: `docs/PLAN.md`. Schema: `docs/schema.md`. Engineering guidance (binding, cite as `D<n>`): `docs/ENGINEERING.md`.
Next work, in order with its pass/fail gates: `docs/ROADMAP.md` (R1 rate verifiability → R2 concession/debt → R3 state tolls → R4 traveller product). Do not start a roadmap item before its gate is defined; do not mark one done without a hashed source.

## Pipeline (run in this order)

1. `python3 collectors/fetch_ihmcl.py` — IHMCL monthly ETC / annual-pass / MLFF PDFs. **Must go through ocitwo** (`Skills/ocitwo-access/scripts/ocitwo.sh`): ihmcl.co.in returns Cloudflare 403 from the sandbox. Script does this itself; it wipes the remote tmp dir first.
2. `python3 collectors/parse_ihmcl_etc.py` · `parse_ihmcl_pass.py` · `parse_ihmcl_mlff.py` — x/y-position column parsing from `pdftotext -layout` (column x-positions are stable per report family; naive whitespace splitting silently merges `plaza + PIU`). Each report prints rows, months, and a class-sum vs total sanity check.
3. `python3 collectors/build_all.py` — deterministic build of `data/tollpedia.duckdb` from `data/rajmarg_snapshot.duckdb` (NHAI master, 2026-09-06) + the clean CSVs: `plaza` (master rows + synthetic ids 900001+ for IHMCL-only names), `plaza_alias`, `monthly_etc/pass/mlff`, `rate`. Never parameter-bind `read_csv(?)`/`ATTACH ?` here — that DuckDB build rejects it; use literal paths.
4. **Provenance chain — run before exporting:** `build_registry.py` → `link_registry.py` →
   `import_tmcc_lanes.py` → `import_acquirer_portals.py` → `build_acquirer.py` → `build_quality.py` → `build_economy.py` → `build_verification.py`.
   `build_all` alone drops `plaza.netc_code`/`identity_method` (added by `build_registry`), so
   exporting straight after step 3 fails on `netc_code`. `build_acquirer` needs `link_registry`
   first because bindings resolve on NETC plaza codes.
5. `python3 collectors/fetch_poi.py` + `build_poi.py` — Overture places (India bbox, curated categories) → nearest plaza ≤ 7 km. Quarterly.
6. `python3 collectors/build_economy.py` (idempotent here) then `export_web.py` — writes `web/` (`plazas.json`, `nearby/`, `series/`, `economy.json`). zo.space API routes (`/api/tollpedia/*`) and pages (`/tollpedia`, `/tollpedia/money`) read `web/` from disk.
7. `python3 collectors/version_data.py` — **last step** (D23). Content-addresses the warehouse tables, `data/clean/`, `data/sources.csv` and `web/`, writes `data/versions/<v>.json` (commit it) + `data/versions/INDEX.md`, and points `web/version.json` at them. Re-run after any rebuild; `verify.py` fails while the stamp is stale.

**Quirks that cost a day if forgotten:** fact CSV columns load as VARCHAR (always cast before summing); `snap.plazas.PIU`/`RO` are stringified struct lists — extract with regex, not `json_extract`; `monthly_mlff` legitimately has only ~29 rows (GNSS pilot plazas only).

## Rules

- Never estimate a rate or a revenue figure. Missing is missing.
- Every IHMCL→NHAI name match lives in `plaza_alias` with method + score. Improve the matcher, don't hand-patch silently.
- POI distance is straight-line; say so anywhere it is displayed.
- Do not scrape Google/Yelp/Booking ratings into the DB. Outbound links only.
- Public pages: `/tollpedia` (map), `/tollpedia/money`, `/tollpedia/coverage`. SI-attribution ask: `docs/RTI-VENDORS.md` (draft, unfiled). Repo: `github.com/CCAgentOrg/tollpedia` (code, schema, docs, `data/clean/` CSVs; binaries and `web/` are gitignored). OG: `· Tollpedia` + `/images/og/cashlessconsumer.png` unless an identity card is added.

## Module state (2026-12-04)

Built and live: plaza master (1,227 NHAI + 324 IHMCL-only synthetic), notified rates (4 classes ×
4 trip types), monthly ETC/pass/MLFF facts, POI radius join (1,212 plazas have nearby files),
police-jurisdiction join (`police` 2,122 stations → `plaza_police`, 1,051 plazas matched ≤15 km;
`web/police.json` = the 1,051 plaza-nearest stations drawn as a map overlay), `web/` export,
`/tollpedia` (map, plaza panel, Police tab + Police overlay toggle) and `/tollpedia/money` pages,
`/api/tollpedia/{plazas,meta,nearby/:id,series/:id,economy,police}` routes.

Police sources are deliberately two-sided: NHAI's own `NearestPoliceStationName/No` field (1,043
plazas, has a phone, no coordinates) and Overture `police_station` POIs (coordinates + distance).
Where both exist they agree — e.g. Ladowal: NHAI "Ladowal Police Station, Distt. Ludhiana" vs
Overture "PS Ladhowal" 20 m from the barrier. Never merge the two silently; the panel shows the
NHAI station and the mapped nearest separately.

**Acquirer layer (2026-12-06).** `acquirer` (dimension) + `plaza_acquirer` (one row per validity
window; `valid_to IS NULL` = current; views `plaza_acquirer_current` / `_changes` / `_history`),
built by `collectors/build_acquirer.py` from `data/clean/acquirer_members.csv` and
`data/clean/plaza_acquirer.csv` (rows keyed by `netc_code` or `plaza_id`; unresolved rows are
printed, never dropped). **First data, 2026-12-06:** Airtel Payments Bank's NETC acquiring portal
(`netcacq.airtelpayments.bank.in`, annual-pass flow, `fetch-plaza-list`) returns the plazas it
acquires — 114 listed, 97 map into our register (`method=acquirer_portal`, `tier=T2`), 17 do not
(mostly state-road: RSRDC, 570xxx series). Import with `collectors/import_acquirer_portals.py`
from a saved `data/raw/vendors/acquirer_portal_<bank>_<date>.json` + `.meta.json` sidecar (never
store session cookies). **Second source (same day):** the NETC merchant search behind
`rajmargyatra.nhai.gov.in/nhai/api/monthlypassredirect` — 2,590 merchants whose option values are
`plazaCode~acquirerId`; `collectors/import_acquirer_merchant_search.py` parses the saved HTML into
bindings (1,081 matched, 1,509 unmatched non-toll/state entries; 15 acquirer IDs → 9 banks,
2 processor tenants, 2 hosts no document names). The per-plaza redirect needs a case-sensitive captcha (static image); the list
itself does not. That portal is behind Cloudflare — replay captures from ocitwo, not the
sandbox. `/tollpedia/coverage` shows 1,081 of 1,579 (68.5%) and `/api/tollpedia/acquirer` serves
current bindings + change history. Remaining fill paths: `docs/RTI-ACQUIRER.md` (fileable),
award/LOA, acquirer FASTag agreements, other acquirers' portals (each is its own system; the
`netcacq.*` hostname pattern does not generalise). `verify.py` enforces ≤1 current row per plaza, ordered windows, real plaza refs, a
source id and a valid tier on every row — a row without a document cannot enter.

Not built: `debt`, `monetisation`, `contract`, `complaint_period`, `fuel_price`, `amenity`,
`advisory`, `plaza_lane`, `plaza_system`. Their DDL is final in `schema/tollpedia.sql`; source
inventory in `docs/PLAN.md` §5a. Do not populate them from memory or press releases without a
citation row.

**Lanes: now sourced from a government annexure (2026-12-05).** `plaza_lane_count` holds the
lane count per plaza from IHMCL's TMCC RFP 2025 Annexure-B (`parse_tmcc_annexure.py` →
`import_tmcc_lanes.py`): 1,198 rows, 1,172 matched to a plaza, 13,208 lanes. Coverage of a lane
count is 1,380 of 1,579 plazas (87.4%) once NHAI's `Toll_Lane` is the fallback — up from 931.
On the 716 plazas where both exist: equal 493, NHAI higher 58, TMCC higher 165 (TMCC avg 10.7 vs
NHAI 10.1). Export shows `lanes` (best count) + `ls` (`tmcc`|`nhai`) + both raw fields.
It is still a COUNT: no direction split, no lane type (ETC / hybrid / manual / OD / spare), no
gantry, no equipment — `plaza_lane` stays empty until a document carries lane-level detail.
The Rajmargyatra detail payload has 89 keys and none of them is lane-level (verified
2026-12-05). There is no published plaza→system-integrator or plaza→acquirer-bank mapping:
IHMCL empanels SIs and tenders ETC scope per package, so attribution comes from the RFP
annexure plus the award/LOA (issues #30, #31). Never call `plaza.lanes` "ETC lanes".

**Vendors (2026-12-05).** `docs/VENDORS.md` + `data/clean/vendor_empanelment.csv` (25 IHMCL-empanelled SIs, 26.04.2024 list) + `data/clean/vendor_web_posture.csv` (A1 corporate-site posture, 12 of 25 domains actually identified). The contractual hygiene bar is quotable from the 2021 RFE (EC-7 certs, EC-9 CERT-In TMS certification, annual CERT-In+SQTC audit as suspension ground). Three rules: empanelled ≠ responsible for a plaza; corporate-site posture ≠ plaza software; a vendor claim ≠ a verified certificate. Acquirer banks are a separate, moving layer — see the acquirer paragraph above. Re-run `collectors/vendor_probe.py` (GET/HEAD only) after adding a domain; it discards any candidate whose homepage does not mention toll/ETC/FASTag.

Verify: `python3 collectors/verify.py` — 33 invariants incl. D10 payload budgets and D23 version freshness; it is the merge gate and must end 0 failed.

Data quirks that cost time before (do not rediscover):
- RajmargYatra `PIU`/`RO` are text blobs shaped like `[{'user_name': PIU-Dharwad, ...}]` — extract
  with a regex, not `json_extract` (not valid JSON).
- The NHAI rate master exposes only 4 classes: `CarRate`, `LCVRate`, `BusRate`, `MultiAxleRate`,
  each with `_single`, `_multi`, `_Mth`, `_comm_reg`. There is no 3-axle / 7-axle / HCM column.
- IHMCL PDFs differ by family: fixed-width rows (2025) vs x-position columns (2026). Parse on x
  coordinates; whitespace splitting merges plaza and PIU.
- Load fact CSVs with explicit column types; `all_varchar=true` then `sum()` fails with BIGNUM.

## Coverage (read before claiming a number)

NH fee plazas: the RajmargYatra master snapshot (1,513 records) **plus** every plaza in the NHAI/IHMCL July-2026 NETC register, so 1,579 records and all 1,211 register codes are present. Identity split: 1,046 exact (name and NETC code), 99 alias (parenthetical/word-order variant, code shown with ≈), 66 register-only (in the register, absent from the API master — no coordinates, no rates, no ETC rows), 368 IHMCL-only names with no register code (closed-loop plaza variants, expressway entries, renamed plazas). State-highway, expressway, bridge and municipal tolls are **still not** collected — zero of 8 flagship state plaza names (Khalapur, Talegaon, Atal Setu, Sea Link, Jewar, Samruddhi, Purvanchal, Mumbai entry points) appear in master, register or ETC data. IHMCL publishes SH only as a national total, never plaza-wise. Inventory + add-path: `file docs/COVERAGE.md`. Public ledger: `/tollpedia/coverage` (payload `web/coverage.json` from `collectors/build_coverage.py`, served by `/api/tollpedia/coverage`). Footer on `/tollpedia` links there; keep all three true.

## Information-quality rubric
Every plaza carries a 0–100 score and A–E grade from `collectors/build_quality.py` → `plaza_quality_graded`; exported as `q`/`qm`/`qp` in `web/plazas.json` and served at `/api/tollpedia/quality`. Weights, grade bands and honesty rules: `docs/RUBRIC.md`. Never impute a missing field to raise a score; rerun after any parse or crosswalk change.

## Provenance layer (added 2026-12-05)

- `data/sources.csv` — every T1 file with sha256; regenerate with `collectors/hash_sources.py`.
- `fee_plaza_registry` + `registry_match` — 1,211 NETC plaza codes from the NHAI/IHMCL
  July-2026 register; plaza.netc_code / plaza.identity_method carry the verdict
  (registry_exact | registry_fuzzy | unmatched). Only `exact` is shown as verified.
- `plaza_quality_graded` — 0-100 rubric, five pillars (identity 25, money 25, traffic 20,
  place 15, admin 15). Grades A-E; shown per plaza and per list row.
- `data/verification.csv` — claims diffed against PIB/press figures with verdicts.
  FY26 money is +10.2% vs the ₹70,278 cr reference while counts agree (-2%): keep it
  labelled `open`, never "explained by scope" without evidence.
- Tiers and next targets: `docs/PROVENANCE.md`. Rates are still single-source (T2
  RajmargYatra); the next climb is gazette fee orders per plaza + a second rate snapshot.

## Sourcing tiers (read docs/PROVENANCE.md before changing any figure)

T1 hashed government documents and registers · T2 RajmargYatra snapshot 2026-09-06 ·
T3 Overture places · T4 our inference. Every stored source is hashed into `data/sources.csv`
(`collectors/hash_sources.py`). `data/verification.csv` is the cross-check ledger: a gap is never
labelled "explained" without a named exclusion list — unexplained stays `open`.
