# Tollpedia coverage — what is in, what is out

Status as of 2026-12-05. Live page: https://cashlessconsumer.zo.space/tollpedia/coverage (payload: `/api/tollpedia/coverage`, built by `collectors/build_coverage.py`). This page exists so the map never implies more coverage than it has.

## Verdict

**National Highways: covered. State roads, expressways, bridges and municipal tolls: not covered.**

| Layer | Source | Count | Status |
| --- | --- | --- | --- |
| NH fee plazas (master, coordinates, notified rates, PIU/RO, concessionaire) | NHAI via RajmargYatra | 1,513 master records + 66 register-only rows = 1,579 | live |
| Plaza names appearing in IHMCL monthly ETC reports, unmatched to the master | IHMCL | 352 (synthetic ids 900000+) | live, no coordinates |
| NETC register codes present | NHAI/IHMCL July-2026 register | 1,211 of 1,211 (1,046 exact, 99 alias, 66 register-only) | live |
| Monthly FASTag traffic + collection, plaza-wise | IHMCL monthly ETC / MLFF / annual-pass PDFs | 1,326 names, 22 months (2025-01 → 2026-10) | live |
| Nearby services (stay/eat/fuel/repair/medical/cash/police) | Overture 2026-11-18 | 129,591 POIs at 1,212 plazas | live |
| **State highway tolls, state expressways, bridges, municipal entry points** | — | **0** | **not collected** |

## The proof that state tolls are missing

Eight flagship state/expressway toll points were looked up in both the master and every month of IHMCL revenue data. All returned zero rows:

| Toll point | Operator | In master | In ETC data |
| --- | --- | --- | --- |
| Khalapur (Mumbai–Pune Expressway) | MSRDC | 0 | 0 |
| Talegaon/Urse (Mumbai–Pune Expressway) | MSRDC | 0 | 0 |
| Atal Setu / MTHL | MMRDA | 0 | 0 |
| Bandra–Worli Sea Link | MSRDC | 0 | 0 |
| Jewar (Yamuna Expressway) | YEIDA | 0 | 0 |
| Samruddhi Mahamarg | MSRDC | 0 | 0 |
| Purvanchal Expressway | UPEIDA | 0 | 0 |
| Mumbai entry points (Mulund etc.) | MSRDC/MCGM | 0 | 0 |

Reproduce: `python3 collectors/build_coverage.py` — it prints the flagship hit count (currently 0) and writes `web/coverage.json`, which is what the page renders.

## Why it is missing

1. **IHMCL publishes state tolling only as a national total.** Its homepage tables are titled "FY-wise ETC FASTag Transaction/Collection for NH, MoRTH, SH Toll Plazas" — one number for all SH, no plaza breakdown. The plaza-wise monthly PDFs (which we parse) contain NH/MoRTH fee plazas only.
2. **The NHAI master has no state records.** RajmargYatra's plaza API is NHAI's own estate.
3. **State tolling is 25+ separate fiefdoms.** Each state road corporation, expressway authority or municipal body publishes its own rates, usually as a PDF notice or a single HTML table, and some publish nothing. There is no national registry to join against.
4. **Scale is material.** Odisha alone runs about 42 state-highway toll gates against ~11 NHAI plazas (TOI, Nov 2024). A map that shows only NH plazas is misleading in exactly the states with the most state tolls — Maharashtra, UP, MP, Odisha, Karnataka.

## Source inventory to close the gap

Probed on 2026-12-04 from the sandbox and ocitwo. `200` = reachable and parseable.

| Authority | State | Covers | URL | Probe |
| --- | --- | --- | --- | --- |
| TNRDC | TN | 2 plazas + rate table by class | https://www.tnrdc.com/toll-rates/ | 200, HTML table |
| UPEIDA | UP | Purvanchal, Bundelkhand, Agra–Lucknow, Ganga expressways | https://upeida.up.gov.in/ | 200, PDF notices |
| KRDCL | KA | state road corridors | https://krdcl.in/ | 200 (redirect from krdcl.in) |
| MSRDC | MH | Mumbai–Pune Expwy, Samruddhi, 5 Mumbai entry points, Sea Link | msrdc.co.in (unresolved from sandbox) | retry via ocitwo |
| MPRDC | MP | state highways | — | unprobed |
| GSRDC | GJ | state highways | — | unprobed |
| RSRDC | RJ | state highways | — | unprobed |
| KRFB | KL | state roads | — | unprobed |
| WBHDC | WB | state highways | — | unprobed |
| HRBC | WB | Vidyasagar Setu / Howrah bridge tolls | — | unprobed |
| YEIDA | UP | Yamuna Expressway | — | unprobed |
| CIDCO / MMRDA | MH | Sion–Panvel, Atal Setu | — | unprobed |
| HMDA concessionaires | TG | ORR Hyderabad | — | unprobed |
| State PWD / B&R wings | PB, HR, BR, OD, AS, AP, TG | residual state tolls | — | unprobed |

Third-party cross-check only (not a source of truth): `github.com/ForceGT/india-toll-plazas` claims 1,674 plazas including state highways, partly manually curated. Useful to spot what we are missing; never to assert a rate.

## How state plazas get added (M10)

1. `state_authority` row per body: name, state, url, data format, last probe date, status.
2. `state_plaza` rows under ids 2000+ (keeps NHAI ids untouched): name, authority, road, lat/lon, rate table, source URL, `rate_as_of`.
3. `state_rate` rows: same vehicle-class grid as `rate`, but with `source_url` and `notification_date` mandatory.
4. Discovery without coordinates: state portals that list names only get geocoded from Overture `toll_station`/road POIs or the plaza's own address, and are flagged `geo_confidence = inferred` until checked.
5. Revenue: there is no public plaza-wise state revenue feed. `monthly_etc` stays NH-only. State plazas show rates and location, not traffic — and the UI must say so per plaza.
6. Never merge a state plaza into an NH plaza row; a toll point can be operated by a state body on a national highway (e.g. Mumbai entry points) and must carry `operator` separately from `network`.

## Rules that follow from this

- Footer on `/tollpedia` states: NH fee plazas only — state, municipal and bridge tolls not yet included.
- `/tollpedia/money` totals are NH/MoRTH collections only; do not present them as "India's toll revenue".
- Any state figure that appears in copy must cite the state authority's own notice, not our aggregate.

## Acquirer bank mapping — 1,081 of 1,579 (68.5%), 2026-12-06

Who settles FASTag money at a plaza is a bank, not the system integrator. The fact is recorded at
NPCI (plaza code × Acquirer ID) and in IHMCL's on-boarding paperwork; NETC PG §9 defines
re-acquisition, so the answer changes over time per plaza. **No agency publishes the mapping.**

The warehouse carries it anyway, ready for the first sourced row: `acquirer` (dimension) and
`plaza_acquirer` (one row per validity window, `valid_to IS NULL` = current), built by
`collectors/build_acquirer.py` from two hand-editable files, `data/clean/acquirer_members.csv` and
`data/clean/plaza_acquirer.csv` (rows keyed by `netc_code` or `plaza_id`). `/tollpedia/coverage`
shows the sourced fraction; `/api/tollpedia/acquirer` serves the current bindings and the
re-acquisition history. First seed came from the acquirers' own portals: Airtel Payments Bank's
NETC acquiring site lists 114 plazas, 97 of which key into our register (see `docs/VENDORS.md`).
Next fill paths, in order of reach: RTI to IHMCL/NHAI (`docs/RTI-ACQUIRER.md`), award/LOA
documents naming plaza and bank, acquirer FASTag agreements, concessionaire disclosures.
Every row needs a `source_id` and an evidence tier; verify.py refuses unsourced rows.

Second, and much bigger, source: the NETC merchant search behind
`rajmargyatra.nhai.gov.in/nhai/api/monthlypassredirect`. The page is a picker of 2,590 NETC
merchants whose option values are `plazaCode~acquirerId` — the NPCI mapping itself, rendered
client-side. 1,081 of those codes resolve into our register (`collectors/import_acquirer_merchant_search.py`,
capture `data/raw/vendors/acquirer_merchant_search_rajmarg_2026-12-06.html`); 1,509 are
non-toll merchants (malls, parking) or state-road plazas outside the register. Fifteen acquirer IDs appear and collapse to nine banks — HDFC, Axis, ICICI (two IDs: national
and a Maharashtra instance), IDFC FIRST, Kotak, IDBI, Jio Payments Bank, Indian Bank, Airtel
Payments Bank (two IDs) — plus two processor tenants (Hitachi Payments, ViaPlus) and two the
host does not name (`myfastagnation.co`, `onlinepass.maximusinfoware.in`), which stay labelled
`Unidentified acquirer (host)` until a document names the bank. The picker's
captcha is a static image (`/netc-proxy/assets/image/<n>.jpg`) with a case-sensitive answer:
the captcha gates only the per-plaza redirect, not the list itself. Re-capture monthly: a
plaza whose `acquirerId` changes yields a closing window plus a new current row (NETC PG §9.3
re-acquisition), which is the point of storing windows rather than a single field.

First real source: Airtel Payments Bank's NETC acquiring portal. The annual-pass flow on
`netcacq.airtelpayments.bank.in` calls `POST /netc-portal/online/v1/fetch-plaza-list` and returns
every plaza that acquirer on-boards — 114 entries on 2026-12-06, of which 97 resolve to a register
code (imported by `collectors/import_acquirer_portals.py`; capture + sidecar under
`data/raw/vendors/`). The 17 unresolved ones are mostly state-road plazas absent from the NHAI
register (RSRDC, 570xxx series) — the same state-toll gap this page documents elsewhere, now seen
from inside an acquirer list. The portal sits behind Cloudflare; replay the captured request from
an Indian IP (ocitwo), never from the sandbox, and never commit session cookies.
