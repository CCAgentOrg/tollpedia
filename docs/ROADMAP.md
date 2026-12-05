# Tollpedia roadmap

Status as of 2026-12-05. Baseline is live: 1,579 plaza records, 1,211 NETC register codes resolved,
notified rates for 1,061 plazas, 22 months of ETC/pass/MLFF facts (2025-01 → 2026-10),
129,591 nearby POIs, 2,122 mapped police stations, a 0–100 record-quality rubric on every plaza,
and a public coverage ledger. Everything below is written so each step has a named source and a
pass/fail gate, because the point of this project is that a traveller can check the number.

**Standing rule for every item:** no figure enters the warehouse without (a) a document fetched
into `data/raw/`, (b) a sha256 row in `data/sources.csv` with a tier, (c) a diff against a second
source in `data/verification.csv` where one exists. Unexplained gaps stay labelled `open`.

**Technology**: `docs/ENGINEERING.md` is binding — decisions `D1`–`D22` cover storage, serving,
identity, payload budgets, offline behaviour and the Neon boundary. An issue that needs to break one
says so and stops.

---

## R0 — Baseline (done)

| Item | State |
| --- | --- |
| NHAI master + register identity | 1,579 records · 1,211/1,211 register codes · 1,046 exact, 99 alias, 66 register-only, 368 no-code |
| Rates (4 classes × 4 trip types) | 1,061 plazas · single source (T2 RajmargYatra) — **the weakest link** |
| Traffic | 22 months ETC + annual-pass + MLFF pilot |
| Nearby services | 129,591 POIs ≤ 7 km · 7 categories |
| Police | 2,122 stations · NHAI contact + Overture geometry kept separate |
| Quality rubric | A 836 · B 217 · C 102 · D 67 · E 357 · mean 71 |
| Public | `/tollpedia`, `/tollpedia/money`, `/tollpedia/coverage` |
| Data versioning | every build content-addressed (`data/versions/`, `web/version.json`, `/api/tollpedia/version`) — D23 |

---

## R1 — Make the NH core verifiable (4–6 weeks)

Goal: no consumer-facing number on the site depends on a single unpublished snapshot.

1. **Second rate source per plaza.** Two paths, both free:
   - *Gazette fee notifications* (MoRTH/NHAI, `egazette.gov.in`, NHAI "fee notification" PDFs).
     Rates are re-notified annually per plaza/section, so this also gives the **effective date** and
     the **annual revision history** — which the RajmargYatra API does not.
   - *User-fee display boards*: photos are crowd-sourced, so use them only as a spot-check, never as
     the primary record.
   - Gate: ≥ 400 plazas with an official notification PDF, ≥ 250 for which the notified car rate
     matches the API rate exactly. Mismatches are published as a discrepancy list, not corrected silently.
2. **Rate change detector.** Diff each monthly snapshot of `rate`; any change without a matching
   notification date is flagged `unexplained`. Feeds a CashlessWatch item when a popular plaza moves.
3. **Complaints and grievances.** NHAI grievance/CPGRAMS data, RajmargYatra complaint taxonomy,
   MoRTH parliamentary answers with plaza-wise counts. Gate: one schema (`complaint_period`) with a
   named source per row; no forum/aggregator scraping.
4. **Fuel.** Station-level outlets already come from Overture; prices come from PPAC daily
   (state/district-level, not pump-level). Gate: pump price shown as *state rate on date*, never
   inferred per pump. If a real pump-level feed appears (OMC APIs), add it as a separate tier.
5. **Advisories.** NHAI/state PWD notices, X accounts, and closed-lane data if published. Read-only,
   time-stamped, with expiry. No inference of "current traffic".

Ship: `/tollpedia` gains a **Rate history** tab and a **Discrepancy** filter; `docs/PROVENANCE.md`
records the second source.

---

## R2 — Highway money: monetisation and debt (6–10 weeks, overlaps R1)

This is the accountability layer the site is named for. All T1 documents, all public.

1. **Concession register.** Per plaza/section: concessionaire, contract type (BOT/DBFOT/HAM/TOT/EPC),
   award year, concession period, premium/negative grant, termination date. Sources: NHAI project
   pages, MoRTH annual report annexures, concession agreements on NHAI's site, CAG reports.
   Gate: ≥ 300 plazas carry a concessionaire + contract type; every row cites a document.
2. **TOT / InvIT bundles.** Which plaza bundles were monetised, to whom, for how much, and what the
   investor is now entitled to collect. Sources: NHAI TOT tender documents, InvIT
   (NHIT, Bharat Highways) SEBI filings, PIB releases.
3. **Debt.** NHAI borrowings by instrument and year — bonds (BSE/NSE listings), IEBR from the
   Budget documents, sovereign-guaranteed vs own-balance-sheet split, annual report debt schedules.
   Gate: a debt series with no gaps in years covered, each point traceable to a Budget line or filing.
4. **Maintenance contracts.** O&M contract awards (NHAI tenders/procurement portal), independent
   engineer reports where public, safety-audit findings (MoRTH road safety audits, CAG performance
   audits on maintenance).
5. **Fleet and revenue context.** VAHAN/FASTag issuer counts only if public; otherwise state it as
   not collected.
6. **Plaza software register.** Who may supply the ETC/plaza application, under what hygiene bar,
   and what is externally observable. Shipped as a register + rubric in `docs/VENDORS.md`
   (25 empanelled SIs; RFE EC-7 certificates, EC-9 CERT-In certification of the TMS, annual
   CERT-In + SQTC audit, suspension triggers). Gate for the next step: per-plaza SI attribution
   from an award/LOA document, never from inference.

Ship: `/tollpedia/money` grows from "who collects" to **"who owns, who was paid, who owes, who
maintains"**, with a per-plaza panel section "Money behind this plaza". No dashboard number without
a source link beside it.

---

## R3 — State, expressway and bridge tolls (the hard climb, 3–4 months, incremental)

Today: 0 of 8 flagship state plaza names are in the data (Khalapur, Talegaon, Atal Setu, Sea Link,
Jewar, Samruddhi, Purvanchal, Mumbai entry points). IHMCL publishes SH only as a national total.

Approach is per-authority adapters into one `state_plaza` schema (name, authority, road, chainage,
vehicle-class rates, pass products, coordinates, source document):

1. **Maharashtra** — MSRDC (Mumbai-Pune, Samruddhi), MMVRCL, Atal Setu/MTHL, Sea Link.
2. **Uttar Pradesh** — UPEIDA (Purvanchal, Agra-Lucknow, Bundelkhand, Ganga Expressway).
3. **Tamil Nadu** — TNRDC (already reachable: `tnrdc.com/toll-rates/` publishes a rate table).
4. **Karnataka** — KRDCL / state PWD notifications.
5. **Gujarat, Rajasthan, MP, Bihar, WB, Telangana** — state toll notifications, one at a time.

Rules: a state enters the map only when a *document* is in hand, not when a news article mentions a
rate. Where only a combined notification exists (all plazas of an authority, one schedule), store it
as one document with plaza rows keyed to it.

Gate per state: rates for ≥ 80% of that authority's plazas, coordinates for ≥ 80%, and a
`coverage.json` row that flips `in_master`/`in_etc` to `true` for the flagship names. The
`/tollpedia/coverage` page is updated in the same commit — never after.

---

## R4 — The traveller product (parallel from R1; 2–3 months)

What a person actually needs at 6 a.m. on NH-48, on a phone, with one bar of signal.

1. **Journey toll calculator.** Route A→B → ordered list of plazas crossed → total cost per vehicle
   class. Needs: OSM routing (OSRM/Valhalla self-hosted), plaza-to-road-segment snapping (we have
   coordinates and chainage for 1,227), and a stated assumption set (route taken, class, single trip).
   Gate: 20 hand-checked routes where our plaza sequence matches the official fee list for that
   corridor.
2. **"Next up" strip.** For any point on an NH: next plaza, next fuel, next hospital, next police,
   next eating stop, each with distance and the record-quality grade of its source.
3. **Offline PWA.** Cache the corridor you are on before you lose signal. Target: < 2 MB per 200 km
   corridor; works with JS-only, no map tiles if needed.
4. **Emergency panel.** 112 / 1033 (NHAI helpline) / ambulance / towing / puncture, plus the nearest
   hospital with its Overture/OSM provenance shown.
5. **Cost & experience classification (user-facing).** Per stop: category, brand tier (inferred from
   brand, labelled as inference), and *observed* attributes only. No invented star ratings.
   Crowd-sourced queue time and lane-closure reports are allowed only with (a) a contributor identity,
   (b) a decay window, (c) an "unverified" badge until 3 independent reports agree.
6. **Accessibility and language.** Tamil/Hindi labels for consumer-facing strings; large-type mode.

Ship: `/tollpedia/route` and `/tollpedia/corridor/:nh`. Keep API routes in `web/`-backed Hono so
there is no second source of truth.

---

## R5 — Accountability loop (ongoing, after R1+R2)

1. **Weekly diff report** — rate changes, new/closed plazas, concession awards, debt filings.
   Output goes to `#payments` / CashlessWatch only when it has a source link.
2. **SLA watch** — published complaint-resolution timelines vs observed redress, where data exists.
3. **Comparison view** — same corridor, cost per km by class across states, to expose where a
   traveller pays more for the same road standard.
4. **Open data release** — quarterly CSV/Parquet of plazas, rates, traffic and coverage, shipped with
   `NOTICE` and that build's `data/versions/<version>.json` manifest (D22, D23). Published through
   `zopub` + GitHub tagged `data-v<version>`. This is the artefact journalists cite, and the tag is
   what lets them prove which build they used.

---

## R6 — GNSS / barrier-free transition (watch, then absorb)

MLFF pilots are already in the warehouse (29 rows). Track: pilot plaza list, per-km rate proposals,
the legal instrument replacing plaza-wise fee notifications, and what happens to plaza identity when
barriers go. Keep `plaza_id` stable and map future distance-based charges onto **segments**, so a
2027 traveller can still see what a 2025 trip cost. Gate: a segment table exists before any
per-km rate is displayed.

---

## Tracking on GitHub

Milestones mirror the phases below; every issue carries its own pass/fail gate, and an issue closes
only when that gate is met with a hashed source. Repo: `github.com/CCAgentOrg/tollpedia`.

| Phase | Milestone | Due | Issues |
| --- | --- | --- | --- |
| R1 | [#2](https://github.com/CCAgentOrg/tollpedia/milestone/2) | 2027-01-15 | #1 #2 #3 #4 #5 #6 |
| R2 | [#3](https://github.com/CCAgentOrg/tollpedia/milestone/3) | 2027-02-12 | #7 #8 #9 #10 #11 |
| R3 | [#4](https://github.com/CCAgentOrg/tollpedia/milestone/4) | 2027-03-26 | #12 #13 #14 #15 #16 #17 #18 |
| R4 | [#5](https://github.com/CCAgentOrg/tollpedia/milestone/5) | 2027-02-26 | #19 #20 #21 #22 #23 #24 |
| R5 | [#6](https://github.com/CCAgentOrg/tollpedia/milestone/6) | ongoing | #25 #26 #27 #28 |
| R6 | [#7](https://github.com/CCAgentOrg/tollpedia/milestone/7) | watch | #29 |

Labels: `data` (warehouse/collector), `site` (zo.space page or API), `provenance` (hash, tier,
verification ledger), `blocked-source` (needs a document we cannot yet obtain — do not substitute a
guess: park the issue and say so).

## Sequencing and effort

| Phase | Weeks | Depends on | Hard gate |
| --- | --- | --- | --- |
| R1 rates + complaints + fuel + advisories | 4–6 | — | 250 plazas with matching official notification |
| R2 concession + TOT + debt | 6–10 | — | 300 plazas with sourced concessionaire |
| R3 state tolls | 12–16 | R1 schema | 3 authorities live, coverage page updated in same commit |
| R4 traveller product | 8–12 (parallel) | R1 coordinates | 20 verified routes |
| R5 loop + open data | ongoing | R1, R2 | first quarterly release shipped |
| R6 GNSS | watch | R4 segments | segment table before per-km rates |

## What we are not building

- No live traffic or congestion estimates — we do not have a feed, and guessing is worse than silence.
- No user star ratings or review scraping.
- No "cheapest route" claim that depends on an unverified state rate.
- No personalised financial advice on debt or InvIT instruments.

## Definition of done for the project

A traveller on any NH can answer, with sources: what this stretch costs for my vehicle, when the
rate last changed and by what order, who collects it and who was paid for the right to collect, how
many people actually crossed last month, what is within 7 km at the next barrier, which police
station and hospital cover it, and how good our record of that plaza is. And the coverage page
tells them plainly where we still have nothing.
