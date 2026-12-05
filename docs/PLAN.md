# Tollpedia — plan

A single, map-first, ad-free reference for anyone driving an Indian highway: what the toll
should cost, what is around it, who runs it, and where the money goes.

Inspiration: `maps.reclaim.city/tgsrtc` — one map, one panel, no login, everything on a phone.

Owner: CashlessConsumer. Repo lives here; the public surface is
`https://cashlessconsumer.zo.space/tollpedia`.

---

## 1. Who this is for

| User | Question they arrive with |
| --- | --- |
| Car/SUV driver on a road trip | "What will this stretch cost me, and where do I stop?" |
| Truck fleet dispatcher | "Which plazas eat my margin, where are the weighbridges and diesel?" |
| Bike / small-car commuter | "Is this plaza even charging me? Can I avoid it?" |
| Local resident near a plaza | "Who decided this rate, who holds the contract, how do I complain?" |
| Researcher / journalist | "Where does toll money go, who owns the SPV, what is the debt behind it?" |

Non-goals: navigation (Google/OSM already do it), ticketing, payments, live traffic speed,
real-time queue prediction (no public feed exists), personalised advice.

## 2. Design principles

1. **Map + one panel.** The map is the index; a plaza opens a single scrollable sheet.
2. **Answer before detail.** "You pay ₹125 now" before the rate matrix.
3. **Say where a number came from.** Every block carries a source + as-of date. Rate order
   numbers, IHMCL report month, Overture release date.
4. **Never invent.** Missing data is "—" plus the reason. No estimated prices dressed as facts.
5. **Offline-tolerant, low-bandwidth.** Static JSON behind an API route; no heavy map tiles
   beyond one vector style; panels render without the map.
6. **No login, no ads, no tracking.** Anything we cannot show honestly, we do not show.

## 3. What already exists (built and live)

| Piece | State | Source |
| --- | --- | --- |
| Plaza master: name, NH, state, PIU/RO, lanes, project type, concessionaire, phone, chainage, lat/lon | 1,227 NHAI rows + 324 IHMCL-only rows = **1,551** | RajmargYatra snapshot 2026-09-06 |
| Notified rates per class/trip | 1,061 plazas, 16,319 rate rows | RajmargYatra rate master |
| Monthly ETC traffic + collection per plaza | 22 months (2025-01 → 2026-10), 27,593 rows | IHMCL monthly reports |
| Annual-pass crossings | 10,980 rows, 2025-01 → 2026-10 | IHMCL annual-pass reports |
| MLFF pilot plazas (GNSS/ANPR) | 29 rows | IHMCL MLFF report |
| Nearby services | 129,591 POIs within 7 km of 1,202 plazas | Overture Maps 2026-11-18 (ODbL) |
| Money view | state/operator/top-plaza aggregates, ₹1.43 lakh crore ETC collection in window | derived |

Gaps we know about: PIU/RO for 77 plazas, no lane-level queue data, 324 plazas lack
coordinates (IHMCL-only names), 490 plazas have no notified-rate row, POI coverage is thin in
rural stretches.

## 4. Modules

### M1 — Plaza & rate core (done)
Rate card per vehicle class (car/jeep, LCV, bus/truck, multi-axle, OSV) and trip type
(single, return/multi, monthly, commercial registration), local-pass flag and rate, rate
revision date + order reference. Show "you pay now" for the selected class.

### M2 — Traffic & revenue (done, extends)
Per-plaza monthly ETC count and collection; corridor totals; state totals; operator league
table; revenue per lane; MLFF/e-notice exposure; annual-pass uptake. Caveat line: IHMCL
figures are FASTag/ETC crossings, not audited NHAI revenue.

### M3 — Nearby services (done, needs depth)
Grouped as **Stay / Eat / Fuel / Repair / Medical / Cash / Supplies**, each POI carrying
distance, brand, phone, website, confidence. Cost and experience are handled as explicit,
labelled inference tiers, never as a claim about the business:

- Stay: tier 1 (budget chains, dorms), tier 2 (mid), tier 3 (premium), plus dhaba/guesthouse
  when the name says so. Price *band*, not price. Must be labelled "brand-tier inference".
- Eat: dhaba / restaurant / food court / cafe, with `veg` signal where the name or OSM tags
  allow it.
- Repair: puncture/tire, car garage, truck repair, towing, roadside assistance.
- Medical: hospital, clinic, pharmacy, ambulance/EMS, blood bank.
- Cash/ATM, fuel brand, EV charging, public toilet, rest stop, weighbridge.

Next: fold in trucker-relevant layers (dhaba-with-parking, tyre shops open at night is
unknowable — do not fake it), and let a user filter by "what I need in the next 20 km".

### M5a. Police jurisdiction overlay — shipped 2026-12-04

Two sources, kept separate and labelled:

1. **NHAI-declared station** per plaza (`plaza.police_station`, `police_phone`) — what the
   concessionaire prints on the plaza page. Coverage 1,043/1,551.
2. **Mapped station** (`police`, `plaza_police`) — Overture `police_station`, joined to plazas
   ≤ 15 km; 2,122 stations touch 1,051 plazas. Rendered as a `Police` overlay toggle on the map
   and as a group in the plaza panel, with distance.

What it is and is not: a station *point* plus the NHAI-declared name is a proxy for "who turns up",
not a legal jurisdiction polygon — no public police-boundary layer exists. Where the two sources
agree (Ladowal, id 125: 20 m apart, same station) the panel shows one row; where they disagree both
are shown. Rural gaps are real: 500 plazas have no mapped station inside 15 km, and the panel says
"none mapped" rather than guessing the nearest town's thana.

Next: helpline numbers by state (100 / 112 / highway patrol), and a "nearest PS en route" strip in
the corridor view once corridor ordering lands.

### M10 — State tolling (biggest gap, builds next)

Verified 2026-12-04: our map is NH-only. State-highway, expressway, bridge and municipal tolls are absent from both the NHAI master and IHMCL plaza-wise data; IHMCL reports SH only as a national total. Evidence and the ranked source list (TNRDC, UPEIDA, KRDCL, MSRDC, MPRDC, GSRDC, RSRDC, KRFB, WBHDC, HRBC, YEIDA, CIDCO/MMRDA, HMDA) live in `docs/COVERAGE.md`.

Build order, one authority per run, cheapest first:

1. TNRDC — HTML rate table, 2 plazas. Proves the parser shape end to end.
2. UPEIDA — 4 expressways, PDF notices; rate grid per expressway, not per plaza.
3. KRDCL, MPRDC, GSRDC, RSRDC — state highway lists, mostly PDF.
4. MSRDC — highest value (Mumbai–Pune, Samruddhi, 5 city entry points, Sea Link); site unreachable from the sandbox, fetch via ocitwo.
5. Bridge/municipal singletons: Atal Setu, Sea Link, Vidyasagar Setu, Sion–Panvel.

Acceptance per authority: `state_authority` row with probe date and status; `state_plaza` rows under ids 2000+; `state_rate` rows carrying `source_url` + `notification_date`; coordinates marked `inferred` unless the authority publishes them. No state plaza may be merged into an NH plaza row, and no state revenue figure may be invented — `monthly_etc` stays NH-only.

## 6. Build order

1. **Now → next**: money view page, corridor trip-cost calculator, fuel layer, brand + tier
   badges in the nearby panel, POI quality pass on 30 high-traffic corridors.
2. **Then**: contracts (M6) from plaza master + NHAI/CPPP tender notices; complaints (M7)
   aggregate first, plaza-level later; TOT/InvIT (M5) with a sourced ledger.
3. **After**: fuel price archive (M8), advisory pages (M9), corridor-level pavement and
   incident data, offline PWA, Tamil/Hindi UI strings.

## 7. Engineering

- Collectors: Python, one file per source, each idempotent, each writing to `data/raw` then
  `data/clean`. Rebuild: `python3 collectors/build_all.py && python3 collectors/build_economy.py
  && python3 collectors/export_web.py`.
- Indian-hosted sources (ihmcl.co.in behind Cloudflare) are fetched through the ocitwo Mumbai
  box; never retried from the US sandbox.
- Serving: static JSON + a thin Hono API on zo.space (`/api/tollpedia/*`), pages render from
  that. Neon/Postgres only if we add writes (crowd reports, watchlists) — not needed for read.
- Every figure displayed must be traceable to a row with a source and a date.

## 8. Risks and honesty rules

- **Rate accuracy**: rates change by notification; a stale rate can cost a driver money. Show
  the effective date on every card and keep a "verify at the plaza" line.
- **Name matching**: 324 IHMCL plaza names do not exist in the NHAI master; 320 were matched
  fuzzily. Mismatched names put revenue on the wrong plaza. Keep `plaza_alias.method` visible
  in the UI when it is not `exact`.
- **POI privacy**: show businesses, never individuals. No user reviews imported.
- **Complaints**: aggregate, never personal data, never a named citizen.
- **No NHAI endorsement**: the footer must stay "Not an official NHAI product".

---

### M4 — Corridor & trip (partial)
Plazas grouped by NH; inside a corridor ordered by chainage where available. Next: a
"route cost" tool — pick two plazas on one corridor, sum notified single-trip rates per class,
show each plaza with its rate and the running total. Requires corridor-level chainage
normalisation (master chainage is free text and inconsistent).

### M5 — Monetisation & debt (to build)
Track the financial plumbing behind the plaza:

- **Public debt**: NHAI bond issues, outstanding borrowings, interest cost, CAG/Parliament
  answers, MoRTH annual report chapters.
- **InvIT**: NHAI InvIT units, distribution per unit, asset transfer batches, sponsor support.
- **TOT bundles**: parcel number, plazas included, reserve price, winning bid, concessionaire,
  concession period, premium/negative grant.
- **Asset recycling totals** and what was pledged against what.
- **Where it surfaces on a plaza page**: "this plaza was monetised in TOT bundle 12
  (2023), concessionaire X, 30 years" — plus the corridor's debt load in the money view.

Data sources to harvest: NHAI annual reports + investor pages, PIB releases, MoRTH annual
report, CAG audit reports, Parliament Q&A, exchange filings of listed road SPVs/InvITs.

### M6 — Contracts & maintenance (to build)
Per plaza/SPV: concession type (BOT-toll, BOT-annuity, HAM, OMT, TOT, state), agreement date,
concession period, contractor/maintenance agency with contact, defect-liability status,
OMT contract value and scope (pavement, structures, incident management), performance
deductions if published, pavement condition where a public source exists.

Surfaces as: "who is contractually responsible for this stretch, and what are they paid to do"
— the single most useful fact when a road is falling apart and nobody answers.

### M7 — Complaints & service quality (to build)
- Aggregate NHAI 1033 grievance data (volume by state/category), MoRTH answers on
  grievances, and any published plaza-level complaint counts.
- Per plaza: "how to complain" (1033, RajmargYatra app, X handle, PIU), what to quote
  (plaza ID, lane, time), and what the law says about queue time.
- Later: crowd-sourced queue reports (open text, opt-in, no PII) — clearly marked as
  unverified self-reports, never mixed with official data.

### M8 — Fuel overlay (partial)
Fuel stations already sit in the POI set with brand; add a dedicated map layer and brand
mix per corridor (HPCL / IOCL / BPCL / Reliance / Nayara / Shell / private). Price feeds are
the hard part: OMCs publish daily retail prices but not as a stable API. Approach: fetch the
public price pages that do exist, keep a dated archive, and show "as of <date>, <district>"
rather than a live-looking number we cannot defend.

### M9 — Advisories & policy layer (to build)
Plain-language explainers attached to the data: annual pass (₹3,075 for 200 crossings — verify
current price from IHMCL FAQ), non-FASTag penalty (1.25× UPI / 2× cash since 15-11-2025),
10-minute queue rule, GNSS/MLFF rollout, plaza closure and new-rate notifications. Each tied
to the plaza where it bites.

## 5. Schema

Warehouse: DuckDB at `data/tollpedia.duckdb`; published as static JSON under `web/`.
Existing tables: `plaza`, `plaza_alias`, `rate`, `monthly_etc`, `monthly_pass`,
`monthly_mlff`, `poi`.

Planned additions live in `schema/tollpedia.sql`:

```
contract(plaza_id, spv, concession_type, agreement_date, concession_end,
         concessionaire, omt_contractor, omt_value_inr, omt_start, omt_end,
         defect_liability_until, source, as_of)
monetisation(asset_id, plaza_ids[], scheme, bundle, year, reserve_inr, bid_inr,
             concession_years, buyer, govt_share, source, as_of)
debt(period, instrument, outstanding_inr, interest_inr, source, as_of)
fuel_station(poi_id, plaza_id, distance_km, brand, operator_class, amenities[],
             price_as_of, source)
complaint_period(period, scope, scope_value, category, count, source, as_of)
advisory(slug, title, body_md, applies_to, effective_from, source)
```

Every row carries `source` and `as_of`; no derived number without a recomputable input.


## 5a. Source inventory for M5–M9 (what to fetch, from where)

| Module | Source | What it yields | Joins to |
| --- | --- | --- | --- |
| M5 debt | NHAI annual report (nhai.gov.in → Publications), MoRTH annual report, CAG civil audit reports on NHAI | borrowings, interest paid, debt-equity, DSCR by year | `debt` (period, instrument, outstanding, interest) |
| M5 monetisation | PIB releases on TOT bundles and InvIT; NHAI "Asset Monetisation" pages; InvIT trust annual reports (NHAI InvIT, exchange filings) | bundle number, plazas included, reserve price, winning bid, concession years, buyer, govt share | `monetisation` (plaza_ids[], reserve, bid, buyer, years) |
| M6 contracts | NHAI concession agreements (site per project), CPPP/e-procure tender documents, RajmargYatra `getTollplazaDetails` (project type, concession type, concessionaire, rate-order date) | agreement date, period, EPC/O&M value, defect-liability, performance deductions | `contract` (plaza_id, kind, value, period, obligations) |
| M7 complaints | NHAI 1033 grievance statistics in Parliament answers (Lok Sabha/Rajya Sabha Q&A), MoRTH annual report grievance chapter, RajmargYatra complaint endpoints (A0/A1 read only) | volumes by state/category, resolution rate, median days | `complaint_period` (period, scope, category, count, resolved) |
| M8 fuel | Overture places (`fueling_station`, `gas_station`) for pumps + brand; OMC published price lists (IOCL/HPCL/BPCL daily price pages) and PPAC "ready reckoner" | pump locations, brand/PSU-private class, district-level dated prices | `fuel_station`, `fuel_price`, `amenity` |
| M9 advisories | MoRTH/NHAI notifications in the Gazette, IHMCL FAQ PDFs, FASTag circulars (NPCI/IHL) | annual pass terms, 1.25×/2× non-FASTag rule, 10-minute queue rule, GNSS/MLFF, rate revisions | `advisory` (slug, applies_to, effective_from, body_md) |

Rules that carry over from the map: every row keeps `source_url` + `as_of`; a missing value stays
NULL rather than being inferred; a bundle whose plaza list cannot be established is stored with
`plaza_ids` NULL and shown as "bundle-level only".

## 5b. Cadence

| Cadence | Job |
| --- | --- |
| Monthly | IHMCL ETC + annual-pass + MLFF PDFs → parse → warehouse → export (`web/`) |
| Quarterly | Re-pull NHAI plaza master (rates, concessionaires, status); Overture release → re-attach POIs |
| Annual | Rate-revision watch, annual-pass price, MLFF/GNSS notifications; NHAI annual report → debt module |
| On news | TOT/InvIT award or bond issue → `monetisation` / `debt` row with the PIB citation |
