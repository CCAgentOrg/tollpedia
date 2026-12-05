# Tollpedia — data provenance and verification

Every number on the site carries a tier. A tier is a claim about *who said it first*, not about
how confident we feel.

| Tier | Meaning | Examples in this project |
|---|---|---|
| **T1** | Primary government document or register, hashed and stored | IHMCL monthly ETC / MLFF / annual-pass PDFs; NHAI–IHMCL NH fee-plaza register (Jul 2026); PIB releases |
| **T2** | Machine-readable official service, single snapshot | RajmargYatra (`rajmargyatra.nhai.gov.in`) plaza master, notified rates, NHAI-declared facility/helpline fields — snapshot 2026-09-06, `rajmarg_snapshot.duckdb` |
| **T3** | Community open data | Overture Maps places 2026-11-18.0 (OSM + Meta + Microsoft) for stay/food/fuel/repair/medical/cash/police within 7 km |
| **T4** | Our inference, labelled as such | Hotel ₹ bands from brand tiering; corridor order (PCA projection along the NH); "you pay now" single-trip sums |

## What is verified today

`data/sources.csv` — 48 stored source files with sha256, byte size, URL and fetch date.
Regenerate with `collectors/hash_sources.py`.

`fee_plaza_registry` — 1,211 NH fee plazas with **NETC plaza code**, state, district,
section, NH number, PIU and NHAI regional office, parsed from the July-2026 IHMCL register.
This is the authoritative identity axis; the monthly ETC PDFs only carry a name.

`registry_match` — how each of the 1,326 distinct IHMCL plaza names maps into the register:
1,102 exact, 90 fuzzy, 134 unmatched. Unmatched are mostly barrier-less (MLFF) entries and
expressway toll points that the register does not list as fee plazas.

`plaza.identity_method` — `registry_exact` (1,055 plazas), `registry_fuzzy` (214),
`unmatched` (244, mostly IHMCL-only synthetic rows). Only `registry_exact` is surfaced to
users as "identity verified"; fuzzy shows a `≈` and says unconfirmed.

## Cross-checks that actually ran

`data/verification.csv`, built by `collectors/build_verification.py`:

| Claim | Reference | Ours | Delta | Verdict |
|---|---|---|---|---|
| FY26 FASTag fee collection | ₹70,278 cr | ₹77,429 cr | +10.2 % | **open** |
| FY26 average daily collection | ₹186 cr/day | ₹212 cr/day | +14.1 % | **open** |
| FY26 transactions | 4.45 bn | 4.362 bn | −2.0 % | matched |
| Annual Pass, 2026-27 | ₹3,075 | ₹3,075 | 0 | matched |

Read the first two together with the third: counts agree within 2 % while money is 10 % higher,
so our implied average ticket is ₹177 against ₹158 in the reference. Either the reference
excludes expressway/BOT SPVs and closed-loop plazas that appear in the per-plaza reports, or the
per-plaza monetary sums double-count something. Until one of those is demonstrated with a named
exclusion list, the verdict stays `open` — no figure on the site should be described as
"reconciled".

## Quality rubric

`plaza_quality_graded` scores each record 0–100 on five pillars:

| Pillar | Max | What earns points |
|---|---|---|
| Identity | 25 | registry match (10), NH + state (5), PIU + RO (5), fee-order reference or revised date (5) |
| Money | 25 | car rate present, all vehicle classes present, rate recency |
| Traffic | 20 | months of IHMCL reporting, recency of last month |
| Place | 15 | coordinates, lanes, POI groups, NHAI police contact |
| Admin | 15 | concessionaire, project type, plaza phone |

Grades: A ≥ 85, B 70–84, C 55–69, D 40–54, E < 40. Distribution on 2026-12-05:
A 842 · B 206 · C 106 · D 67 · E 330, mean 72.

Grades are a statement about *record completeness and sourcing*, not road quality and not
whether the plaza is pleasant.

## Known gaps, in priority order

1. **Rates are single-source.** All rate rows come from one RajmargYatra snapshot (T2). A second
   independent source — gazette fee notifications (`egazette.gov.in`, unreachable from both the
   sandbox and the Mumbai vantage), or concessionaire rate cards — is required before any rate is
   called verified.
2. **State tolls are out of scope.** The register and the monthly reports are NH fee plazas only.
   State highway, municipal and bridge tolls (MSRDC, TNRDC, UPEIDA and peers) need their own
   collectors; TNRDC already publishes a rate table.
3. **Facility fields are declarative.** `hospitals`, `rest_areas`, `weighbridge`, `police_station`
   are NHAI's free-text declarations, not field-checked. POIs within 7 km are a straight-line
   proxy, not a drivable detour.
4. **MLFF is a pilot subset.** Barrier-less counters exist for a handful of plazas from Sept 2026;
   do not read those columns as national coverage.
5. **No polygon sources for jurisdictions.** Police coverage is station points, not legal limits.

## Acquisition log (what was actually tried, 2026-12-05)

| Target | Result | Why it matters |
|---|---|---|
| `tis.nhai.gov.in` (old Toll Information System) | resolves to 164.100.117.11, TCP connect fails from Mumbai vantage and sandbox | The old per-plaza fee sheet is retired; RajmargYatra is the only live NHAI surface |
| `egazette.gov.in` | no response from either vantage | Gazette fee notifications remain the gold standard for rate verification and stay out of reach |
| `morth.nic.in` | no response | Ministry pages unreachable; PIB is the usable official channel |
| `pib.gov.in` | 200 | Official aggregates for cross-checks (FY26 FASTag collection, daily average, annual-pass price) |
| `ihmcl.co.in/nh-toll-plaza/` | 200 PDF | **Win** — 1,211-row NETC-coded fee-plaza register, now `fee_plaza_registry` |
| `fastag.ihmcl.com` | 200, JS app | No public plaza master endpoint; not usable |
| `data.gov.in` search | JS-rendered, needs API key | No toll dataset surfaced |
| `tnrdc.com/toll-rates/` | 200, HTML rate table | Usable later for the state-toll module (Tamil Nadu) |

Next climb, in order: (1) capture rajsthan/UP/ Maharashtra concessionaire rate cards and diff a
sample against RajmargYatra rates — even 30 plazas with an independent card converts the rate
column from single-source to spot-checked; (2) PDF-snapshot PIB releases into `data/raw/pib/` and
extend `verification.csv` to every aggregate claim we publish; (3) ask IHMCL for the plaza-code
mapping table under RTI if the register drifts from the monthly reports again.
