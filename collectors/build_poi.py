#!/usr/bin/env python3
"""Attach Overture POIs to the nearest toll plaza (<= NEAR_KM) and build the
`poi` table in tollpedia.duckdb.

Bucket join: plazas are exploded into their 0.1-degree cell and 8 neighbours,
POIs are bucketed the same way, so the candidate set stays small.
"""
import pathlib

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
POI = ROOT / "data" / "poi_india.parquet"

NEAR_KM = 7.0
GROUP = {
    "hotel": "stay", "lodging": "stay", "resort": "stay", "private_lodging": "stay",
    "bed_and_breakfast": "stay", "inn": "stay", "campground": "stay", "rv_park": "stay",
    "restaurant": "eat", "casual_eatery": "eat", "fast_food_restaurant": "eat",
    "cafe": "eat", "coffee_shop": "eat", "food_court": "eat",
    "gas_station": "fuel", "fueling_station": "fuel", "ev_charging_station": "fuel",
    "automotive_service": "repair", "vehicle_service": "repair",
    "hospital": "medical", "emergency_or_urgent_care_facility": "medical",
    "emergency_department": "medical", "pharmacy_and_drug_store": "medical",
    "specialty_hospital": "medical",
    "atm": "money", "bank_or_credit_union": "money",
    "convenience_store": "supplies", "public_restroom": "supplies", "rest_stop": "supplies",
}


def main() -> int:
    con = duckdb.connect(str(DB))
    con.execute("LOAD spatial" if False else "SELECT 1")  # keep deps minimal
    con.execute("DROP TABLE IF EXISTS poi")
    con.execute(
        """
        CREATE TABLE poi (
          poi_id VARCHAR, plaza_id BIGINT, grp VARCHAR, category VARCHAR,
          name VARCHAR, brand VARCHAR, lat DOUBLE, lon DOUBLE, dist_km DOUBLE,
          phones VARCHAR, website VARCHAR, address VARCHAR, confidence DOUBLE,
          source VARCHAR DEFAULT 'overture:2026-11-18.0'
        )
        """
    )
    con.execute("CREATE OR REPLACE TEMP TABLE p AS SELECT plaza_id, name, lat, lon FROM plaza WHERE lat IS NOT NULL")
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE pcell AS
        SELECT plaza_id, floor(lat * 10) + dx AS yb, floor(lon * 10) + dy AS xb
        FROM p, (VALUES (-1), (0), (1)) a(dx), (VALUES (-1), (0), (1)) b(dy)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE cand AS
        SELECT o.id AS poi_id, c.plaza_id, o.basic_category, o.name, o.brand,
               o.lat, o.lon, o.phones, o.websites, o.confidence, o.address,
               2 * 6371 * asin(sqrt(
                 pow(sin(radians(o.lat - p.lat) / 2), 2) +
                 cos(radians(p.lat)) * cos(radians(o.lat)) *
                 pow(sin(radians(o.lon - p.lon) / 2), 2))) AS dist_km
        FROM '{POI}' o
        JOIN pcell c ON floor(o.lat * 10) = c.yb AND floor(o.lon * 10) = c.xb
        JOIN p ON p.plaza_id = c.plaza_id
        """
    )
    con.execute(
        f"""
        INSERT INTO poi
        SELECT poi_id, plaza_id, NULL, basic_category, name, brand, lat, lon, dist_km,
               phones[1], websites[1], address, confidence, 'overture:2026-11-18.0'
        FROM (
          SELECT *, row_number() OVER (PARTITION BY poi_id ORDER BY dist_km) rn
          FROM cand WHERE dist_km <= {NEAR_KM}
        ) WHERE rn = 1
          AND (
            basic_category NOT IN ('lodging','private_lodging')
            OR regexp_matches(lower(coalesce(name,'')), 'hotel|lodge|motel|inn\b|resort|guest ?house|homestay|stay|residency|rooms|oyo|treebo|ginger|sarovar|zostel|yatri|dharam|rest ?house|banquet')
          )
        """
    )
    for cat, grp in GROUP.items():
        con.execute("UPDATE poi SET grp = ? WHERE category = ? AND grp IS NULL", [grp, cat])
    con.execute("DELETE FROM poi WHERE grp IS NULL")
    n, plazas = con.execute("SELECT count(*), count(DISTINCT plaza_id) FROM poi").fetchone()
    print(f"{n:,} POIs linked to {plazas:,} plazas (<= {NEAR_KM} km)")
    for g, c in con.execute("SELECT grp, count(*) FROM poi GROUP BY 1 ORDER BY 2 DESC").fetchall():
        print(f"  {c:>7,}  {g}")
    print("plazas with no POI:", con.execute(
        "SELECT count(*) FROM plaza WHERE plaza_id NOT IN (SELECT plaza_id FROM poi)").fetchone()[0])
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
