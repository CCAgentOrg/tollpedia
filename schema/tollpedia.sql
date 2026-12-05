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
