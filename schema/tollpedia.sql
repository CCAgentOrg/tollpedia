-- Tollpedia planned schema (tables marked [live] exist in data/tollpedia.duckdb today).

-- [live] plaza: NHAI RajmargYatra master + IHMCL-only synthetic rows
--   plaza_id BIGINT, name, nh_no, state, lat, lon, chainage, tollable_length_km, lanes,
--   project_type, concession_type, concessionaire, contractor_manager, piu, ro,
--   emergency_services, rest_areas, weighbridge, hospitals, police_station, police_phone,
--   rate_revised_on, rates_effective_from, rate_order, active, synthetic, slug, snapshot_date
--
-- [live] plaza_alias: ihmcl_name -> plaza_id, method(exact|fuzzy_piu|fuzzy_global|synthetic), score
-- [live] rate: plaza_id, vc_class(car|lcv|bus|mav), trip_type(single|multi|monthly|comm_reg), amount_inr, effective_from
-- [live] monthly_etc: plaza_id, month, car|lcv|bus_truck|axle3|axle4_6|osv counts+amounts, total_cnt, total_amt
-- [live] monthly_pass: plaza_id, month, sj_txn, rj_txn, total_txn
-- [live] monthly_mlff: plaza_id, month, car_cnt, annual_pass_cnt, total_etc_cnt, total_amt, total_enotice_cnt, enotice_amt_received
-- [live] poi: poi_id, plaza_id, grp(stay|eat|fuel|repair|medical|money|supplies), category, name, brand, phone, website, dist_km, confidence

CREATE TABLE IF NOT EXISTS contract (
    plaza_id            BIGINT,
    spv                 VARCHAR,
    concession_type     VARCHAR,   -- BOT-toll | BOT-annuity | HAM | OMT | TOT | state | EPC
    agreement_date      DATE,
    concession_end      DATE,
    concessionaire      VARCHAR,
    omt_contractor      VARCHAR,
    omt_value_inr       DOUBLE,
    omt_start           DATE,
    omt_end             DATE,
    defect_liability_until DATE,
    authority           VARCHAR,   -- NHAI PIU / RO / state agency
    source              VARCHAR,
    as_of               DATE
);

CREATE TABLE IF NOT EXISTS monetisation (
    asset_id            VARCHAR,
    plaza_ids           BIGINT[],
    scheme              VARCHAR,   -- TOT | InvIT | securitisation | monetisation-bundle
    bundle              VARCHAR,
    year                INTEGER,
    reserve_inr         DOUBLE,
    bid_inr             DOUBLE,
    premium_inr         DOUBLE,
    concession_years    INTEGER,
    buyer               VARCHAR,
    govt_share_pct      DOUBLE,
    source              VARCHAR,
    as_of               DATE
);

CREATE TABLE IF NOT EXISTS debt (
    period              DATE,
    instrument          VARCHAR,   -- bond | loan | InvIT unit | etc
    outstanding_inr     DOUBLE,
    interest_inr        DOUBLE,
    ratio_name          VARCHAR,   -- debt-equity, DSCR, interest coverage
    ratio_value         DOUBLE,
    source              VARCHAR,
    as_of               DATE
);

CREATE TABLE IF NOT EXISTS fuel_station (
    poi_id              VARCHAR,
    plaza_id            BIGINT,
    distance_km         DOUBLE,
    brand               VARCHAR,
    operator_class      VARCHAR,   -- PSU | private | cooperative
    amenities           VARCHAR[], -- air, dhaba, washroom, truck-parking, ev
    price_as_of         DATE,
    source              VARCHAR
);

CREATE TABLE IF NOT EXISTS complaint_period (
    period              VARCHAR,   -- YYYY-MM
    scope               VARCHAR,   -- national | state | plaza | piu
    scope_value         VARCHAR,
    category            VARCHAR,   -- excess toll | queue | staff behaviour | road condition | other
    count               BIGINT,
    resolved            BIGINT,
    median_days         DOUBLE,
    source              VARCHAR,
    as_of               DATE
);

CREATE TABLE IF NOT EXISTS advisory (
    slug                VARCHAR PRIMARY KEY,
    title               VARCHAR,
    body_md             TEXT,
    applies_to          VARCHAR,   -- annual-pass | fastag-penalty | gnss | queue-rule | rate-change
    effective_from      DATE,
    source              VARCHAR
);

-- ---------------------------------------------------------------------------

-- M8 fuel price: dated district-level retail price; never presented as a live pump price
CREATE TABLE IF NOT EXISTS fuel_price (
  as_of        DATE,
  state        VARCHAR,
  district     VARCHAR,
  fuel         VARCHAR,   -- petrol | diesel | cng | cng_kg
  price_inr    DOUBLE,
  source_url   VARCHAR,
  fetched_on   DATE
);

-- M3/M6 wayside amenities: the register a concession agreement promises (fuel, food, rest, toilets)
CREATE TABLE IF NOT EXISTS amenity (
  amenity_id   VARCHAR PRIMARY KEY,
  plaza_id     BIGINT,
  kind         VARCHAR,   -- fuel | food | rest_area | toilet | truck_bay | ev_charger | ambulance
  name         VARCHAR,
  operator     VARCHAR,   -- HPCL | IOCL | BPCL | Nayara | Reliance | Shell | private | NHAI
  status       VARCHAR,   -- operational | under_construction | proposed | closed
  lat          DOUBLE,
  lon          DOUBLE,
  source_url   VARCHAR,
  as_of        DATE
);

-- ---------------------------------------------------------------------------
-- M10 state tolling (not yet populated; NH coverage is complete, state is not)
-- ---------------------------------------------------------------------------
-- state_authority: one row per state road corporation / expressway authority /
-- municipal tolling body. status: reachable | blocked | no_public_list | unprobed
CREATE TABLE IF NOT EXISTS state_authority (
    authority_id        VARCHAR PRIMARY KEY,
    name                VARCHAR,
    state               VARCHAR,
    url                 VARCHAR,
    covers              VARCHAR,   -- "Mumbai-Pune Expwy; 5 city entry points"
    data_format         VARCHAR,   -- html_table | pdf_notice | none
    status              VARCHAR,
    last_probe          DATE
);

-- state_plaza: ids start at 2000 to never collide with NHAI plaza_id (<1500).
CREATE TABLE IF NOT EXISTS state_plaza (
    plaza_id            BIGINT PRIMARY KEY,
    name                VARCHAR,
    authority_id        VARCHAR,
    state               VARCHAR,
    road                VARCHAR,   -- state road number, expressway name
    km                  DOUBLE,
    lat                 DOUBLE,
    lon                 DOUBLE,
    geo_confidence      VARCHAR,   -- published | inferred | unknown
    source_url          VARCHAR,
    rate_as_of          DATE,
    notes               VARCHAR
);

-- state_rate: same vehicle-class grid as `rate`; source is mandatory.
CREATE TABLE IF NOT EXISTS state_rate (
    plaza_id            BIGINT,
    vc_class            VARCHAR,   -- car | lcv | bus | mav
    trip_type           VARCHAR,   -- single | return | multi | monthly | comm_reg
    amount_inr          DOUBLE,
    notification_date   DATE,
    source_url          VARCHAR
);

-- plaza_lane_count — the count of tolling lanes at a plaza, as a government
-- document states it. Built by collectors/import_tmcc_lanes.py from
-- data/clean/plaza_lanes_tmcc.csv (IHMCL RFP for the TMCC, 2025, Annexure-B:
-- RO / PIU / plaza / No. of Lanes; 1,198 rows). A count is NOT lane detail:
-- direction, lane type, gantry and equipment stay in plaza_lane, unpopulated.
-- plaza.lanes (NHAI plaza master `Toll_Lane`) is the fallback and is kept beside it.
CREATE TABLE IF NOT EXISTS plaza_lane_count (
    plaza_id            BIGINT,     -- NULL = the annexure row did not match a plaza
    lanes               INTEGER,
    direction           VARCHAR,    -- always 'unknown' here: the annexure has no split
    tmcc_sno            INTEGER,
    tmcc_name           VARCHAR,
    tmcc_ro             VARCHAR,
    tmcc_piu            VARCHAR,
    method              VARCHAR,    -- name_exact | name_dup_piu | fuzzy_unique | unmatched
    score               DOUBLE,
    source_doc          VARCHAR,
    source_tier         VARCHAR,    -- T1
    confidence          VARCHAR     -- confirmed | unmatched
);

-- plaza_lane — one row per physical tolling lane. Planned (issue #30); empty until an
-- RFP annexure, MLFF circular annexure or NHAI lane report supplies it. `direction` is
-- the approach the lane serves; `lane_type` must be observed, never inferred from the
-- FASTag mandate.
CREATE TABLE IF NOT EXISTS plaza_lane (
    plaza_id            BIGINT,
    direction           VARCHAR,   -- outbound | inbound | both | unknown
    lane_no             VARCHAR,   -- as printed in the source (may be non-numeric)
    lane_type           VARCHAR,   -- etc | hybrid | manual | od | spare | unknown
    width_m             DOUBLE,
    gantry              VARCHAR,   -- mlff_gantry | pay_access_gantry | none | unknown
    equipment_make      VARCHAR,
    source_doc          VARCHAR,
    source_tier         VARCHAR,   -- T1..T4 (docs/PROVENANCE.md)
    confidence          VARCHAR    -- confirmed | inferred
);

-- plaza_system — who runs tolling at the plaza and who settles the tag. Planned (issue #31).
-- IHMCL publishes empanelled SIs, not a plaza mapping: a row needs an award/LOA document.
CREATE TABLE IF NOT EXISTS plaza_system (
    plaza_id            BIGINT,
    role                VARCHAR,   -- system_integrator | acquirer_bank | plaza_software
    vendor              VARCHAR,
    contract_ref        VARCHAR,
    valid_from          DATE,
    valid_to            DATE,
    source_doc          VARCHAR,
    source_tier         VARCHAR,
    confidence          VARCHAR    -- confirmed | inferred
);

-- ---------------------------------------------------------------------------
-- plaza_lane (planned, issue #30) — lane-level configuration.
-- Populated only from a named document (IHMCL RFP annexure, MLFF design
-- approval, NHAI circular, or a photographed plaza signage survey with a hash).
-- A plaza with no row means "lane detail not published", never "one lane".
CREATE TABLE IF NOT EXISTS plaza_lane (
    plaza_id            BIGINT,
    direction           VARCHAR,   -- inbound | outbound | both | unknown
    lane_no             INTEGER,   -- as signed at the plaza; NULL when only a count is known
    lane_type           VARCHAR,   -- etc | hybrid | manual | od | spare | gantry | unknown
    gantry              VARCHAR,   -- pay_access | mlf | none | unknown (MLFF plazas)
    equipment_oem       VARCHAR,   -- only when the SAT/PO document names it
    as_of               DATE,
    source_url          VARCHAR,   -- mandatory
    source_tier         VARCHAR,   -- T1…T4
    layer               VARCHAR    -- observed | designed (MLFF circular is designed)
);

-- plaza_system (planned, issue #31) — who runs the ETC stack at this plaza.
-- Attribution is *inferred* unless an award/LOA names the plaza and the vendor.
CREATE TABLE IF NOT EXISTS plaza_system (
    plaza_id            BIGINT,
    role                VARCHAR,   -- system_integrator | acquirer_bank | plaza_software | oem
    vendor              VARCHAR,
    contract_ref        VARCHAR,   -- IHMCL/RFP/... or tender id
    valid_from          DATE,
    valid_to            DATE,
    evidence            VARCHAR,   -- awarded | tendered | inferred
    source_url          VARCHAR,
    source_tier         VARCHAR
);

-- ---------------------------------------------------------------------------
-- acquirer layer (built 2026-12-06). Who settles NETC at the plaza, and when
-- that changed. NPCI holds the binding as plaza code + Acquirer ID; IHMCL
-- on-boards each NETC lane "by an acquirer" and defines re-acquisition
-- (NETC PG sec. 9). Neither publishes a plaza-wise list, so rows arrive one
-- hashed source at a time: an IHMCL/NHAI RTI reply, an award/LOA, an acquirer
-- FASTag agreement naming the plaza, or a concessionaire disclosure.
-- An empty table means "binding not published", never "no acquirer".
CREATE TABLE IF NOT EXISTS acquirer (
    acquirer_id    INTEGER,      -- stable local id
    name           VARCHAR,      -- bank legal name as printed in the source
    short_name     VARCHAR,
    kind           VARCHAR,      -- public | private | sfb | payments_bank
    issuer_live    BOOLEAN,      -- NPCI NETC live-members snapshot; NULL = unknown
    acquirer_live  BOOLEAN,
    source_id      VARCHAR,      -- data/sources.csv key for the membership snapshot
    as_of          VARCHAR
);

-- one row per (plaza, acquirer, valid_from). A change closes the old row
-- (valid_to = month the new acquirer went live) and opens a new one.
-- valid_from/valid_to are copied as printed (YYYY-MM or YYYY-MM-DD).
CREATE TABLE IF NOT EXISTS plaza_acquirer (
    plaza_id       BIGINT NOT NULL,
    acquirer_id    INTEGER NOT NULL,
    valid_from     VARCHAR NOT NULL,
    valid_to       VARCHAR,            -- NULL = current
    method         VARCHAR NOT NULL,   -- netc_onboarding | reacquire | loa | acquirer_agreement | concessionaire_disclosure | rti | signage
    evidence_tier  VARCHAR NOT NULL,   -- T1..T4 (docs/PROVENANCE.md)
    source_id      VARCHAR NOT NULL,   -- row in data/sources.csv
    note           VARCHAR,
    PRIMARY KEY (plaza_id, valid_from)
);

CREATE VIEW IF NOT EXISTS plaza_acquirer_current AS
SELECT plaza_id, acquirer_id, valid_from, method, evidence_tier, source_id
FROM plaza_acquirer WHERE valid_to IS NULL;

CREATE VIEW IF NOT EXISTS plaza_acquirer_changes AS
SELECT plaza_id, acquirer_id, valid_from, valid_to, method, evidence_tier, source_id
FROM plaza_acquirer WHERE valid_to IS NOT NULL
ORDER BY plaza_id, valid_from;

CREATE VIEW IF NOT EXISTS plaza_acquirer_history AS
SELECT * FROM plaza_acquirer ORDER BY plaza_id, valid_from;
