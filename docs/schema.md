# Tollpedia — schema

Warehouse: `data/tollpedia.duckdb`. Web export: `web/*.json` (generated, never hand-edited).

## Identity

`plaza` — one row per physical plaza.

| col | notes |
| --- | --- |
| `plaza_id` | stable int. 1–1227 from the NHAI snapshot; ≥900000 = IHMCL-only plaza with no NHAI master row (kept so revenue is never dropped) |
| `name`, `slug` | slug is the public URL key |
| `nh_no`, `state`, `piu`, `ro` | NHAI administrative geometry; `nh_no` is free-text (`44`, `NE-4`, `1 (NEW 44)`) and is shown as-is |
| `lat`, `lon` | from the NHAI snapshot; 1,227/1,227 geocoded |
| `lanes`, `plaza_type_id`, `project_type`, `concession_type`, `concessionaire`, `contractor_manager` | who runs it and under what contract |
| `tollable_length_km`, `chainage` | free-text section text; **not usable as numeric position** |
| `local_pass_enabled`, `local_pass_rate` | resident pass |
| `emergency_services`, `rest_areas`, `weighbridge`, `truck_laybys`, `hospitals`, `police_station`, `police_phone`, `nhai_phone` | facility notes as NHAI stores them (free text, often stale) |
| `rate_revised_on`, `rates_effective_from`, `rate_order` | provenance of the rate sheet |
| `active`, `source`, `snapshot_date` | |

`plaza_alias` — `ihmcl_name → plaza_id, method (exact|fuzzy_global|unmatched), score`. Every IHMCL join goes through here so matches are auditable.

## Money

`rate` — `plaza_id × vc_class × trip_type → amount_inr, effective_from`.
- `vc_class`: `car`, `lcv`, `bus`, `4to6axle`, `multiaxle`, `7plusaxle`, `hcm_eme`
- `trip_type`: `single`, `return`, `multi` (multi-trip/round-trip book), `monthly`, `comm_reg` (commercial registration / local)
- 1,147 of 1,227 plazas have rates. Missing = not published in the snapshot, never estimated.

## Traffic (published, plaza × month)

`monthly_etc` — IHMCL "VC-wise ETC data": per class `*_cnt` and `*_amt` plus `total_cnt`, `total_amt`. Covers 2025-01 → 2026-10 (22 months). ETC/FASTag lanes only.

`monthly_pass` — annual-pass crossings: `sj_txn` (single journey), `rj_txn` (return journey), `total_txn`.

`monthly_mlff` — MLFF-only counters per plaza name: class counts, e-notice counts (`*_enotice_cnt`), `total_etc_cnt`, `total_amt`, `enotice_amt_received`.

## Places (third-party, attributed)

`poi` — `poi_id, plaza_id, grp, category, name, brand, lat, lon, dist_km, phones, website, address, confidence, source`.
- `grp` ∈ `stay | eat | fuel | repair | medical | money | supplies`
- `dist_km` is haversine straight-line from the barrier, ≤ 7 km
- source: `overture:2026-11-18.0` (Overture Maps places, itself OSM + Meta + Microsoft; ODbL for OSM-derived records)

## Derived, not stored

- **Corridor order.** Chainage is free text, so order along an NH is computed at read time by PCA projection of plaza coordinates and labelled "approximate".
- **Cost band** (`₹`, `₹₹`, `₹₹₹`) for stays: brand-tier inference (premium/mid/budget chain lists). Not a price. Unknown is a valid value.
- **Trip cost**: sum of `rate.single` for the plazas between A and B on the same NH.

## Export contract (`web/`)

`plazas.json` — 1,227 entries: `{id,name,slug,nh,st,lat,lon,piu,ro,lanes,ptype,conc,ph,r{cls:[single,return,multi,monthly,comm_reg]},poi{grp:n},lph,o}`
`series/<id>.json` — `{months[], cnt{cls[]}, amt{cls[]}, tot[[cnt,amt]…]}`
`nearby/<id>.json` — `{grp:[{n,c,b,d,p,w,q,t,lat,lon}]}` (`d` km, `q` confidence, `t` cost band)
`nh.json`, `meta.json` — indexes and provenance.

## Refresh

`collectors/fetch_ihmcl.py` (via ocitwo: ihmcl.co.in 403s the sandbox) → `parse_ihmcl_*.py` → `build_all.py` → `link_registry.py` → `build_quality.py` → `build_economy.py` → `build_coverage.py` → `export_web.py`.
