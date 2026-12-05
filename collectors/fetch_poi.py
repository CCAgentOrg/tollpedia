#!/usr/bin/env python3
"""Extract India POIs from Overture Maps places into a local parquet.

Overture release is bulk-readable from S3 (public, no key). We read the whole
places theme once, prune columns, filter to the India bounding box and to the
category whitelist that matters to a highway traveller, then write
data/poi_india.parquet.

Usage: python3 collectors/fetch_poi.py [--release 2026-11-18.0]
"""
import argparse
import pathlib
import sys

import duckdb

RELEASE = "2026-11-18.0"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "poi_india.parquet"

# India bbox (covers mainland + islands we may care about).
BBOX = dict(xmin=68.0, xmax=97.5, ymin=6.0, ymax=37.2)

# basic_category -> traveller group
GROUPS = {
    "hotel": "stay",
    "lodging": "stay",
    "resort": "stay",
    "private_lodging": "stay",
    "bed_and_breakfast": "stay",
    "inn": "stay",
    "campground": "stay",
    "rv_park": "stay",
    "restaurant": "eat",
    "casual_eatery": "eat",
    "fast_food_restaurant": "eat",
    "cafe": "eat",
    "coffee_shop": "eat",
    "food_court": "eat",
    "gas_station": "fuel",
    "fueling_station": "fuel",
    "ev_charging_station": "fuel",
    "automotive_service": "repair",
    "vehicle_service": "repair",
    "auto_dealer": "repair",
    "hospital": "medical",
    "emergency_or_urgent_care_facility": "medical",
    "emergency_department": "medical",
    "pharmacy_and_drug_store": "medical",
    "specialty_hospital": "medical",
    "atm": "money",
    "bank_or_credit_union": "money",
    "convenience_store": "supplies",
    "public_restroom": "supplies",
    "rest_stop": "supplies",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=RELEASE)
    args = ap.parse_args()

    cats = ", ".join(f"'{c}'" for c in GROUPS)
    src = (
        f"s3://overturemaps-us-west-2/release/{args.release}"
        "/theme=places/type=place/*.parquet"
    )
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("SET s3_region='us-west-2';")

    print(f"reading {src}", flush=True)
    con.execute(
        f"""
        COPY (
          SELECT
            id,
            names.primary                        AS name,
            basic_category,
            taxonomy.primary                      AS category,
            confidence,
            brand.names.primary                   AS brand,
            phones,
            websites,
            operating_status,
            addresses[1].freeform                 AS address,
            addresses[1].locality                 AS locality,
            addresses[1].region                   AS region,
            bbox.xmin                             AS lon,
            (bbox.ymin + bbox.ymax) / 2           AS lat
          FROM read_parquet('{src}')
          WHERE bbox.xmin > {BBOX['xmin']} AND bbox.xmax < {BBOX['xmax']}
            AND bbox.ymin > {BBOX['ymin']} AND bbox.ymax < {BBOX['ymax']}
            AND basic_category IN ({cats})
            AND (operating_status IS NULL OR operating_status = 'open')
        ) TO '{OUT}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """
    )
    n, groups = con.execute(
        f"SELECT count(*), count(DISTINCT basic_category) FROM '{OUT}'"
    ).fetchone()
    print(f"{n:,} POIs, {groups} categories -> {OUT}")
    for g, c in con.execute(
        "SELECT basic_category, count(*) FROM '" + str(OUT) + "' GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall():
        print(f"  {c:>8,}  {g} -> {GROUPS[g]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
