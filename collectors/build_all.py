#!/usr/bin/env python3
"""Rebuild tollpedia.duckdb facts + plaza master deterministically.

Sources
  data/rajmarg_snapshot.duckdb  NHAI RajmargYatra plaza master (1,227 rows, note text)
  data/clean/ihmcl_etc_monthly.csv    IHMCL monthly ETC by plaza x vehicle class
  data/clean/ihmcl_pass_monthly.csv   IHMCL monthly annual-pass crossings
  data/clean/ihmcl_mlff_monthly.csv   IHMCL MLFF pilot plazas (small)

Design notes
  * every IHMCL plaza name resolves to a plaza_id. Unmatched names become
    synthetic plazas (id >= 900001) so no revenue disappears.
  * rates are per-plaza notified rates; class names are normalised to
    car / lcv / bus / mav so the web layer can render one shape.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

import duckdb
from rapidfuzz import fuzz, process

ROOT = Path(__file__).resolve().parent.parent
SNAP = ROOT / "data" / "rajmarg_snapshot.duckdb"
CLEAN = ROOT / "data" / "clean"
DB = ROOT / "data" / "tollpedia.duckdb"

STOP = {"toll", "plaza", "fee", "tollway", "tollways", "tollplaza", "the", "nh", "sh"}

RATE_COLS = {
    "car": "CarRate",
    "lcv": "LCVRate",
    "bus": "BusRate",
    "mav": "MultiAxleRate",
}
TRIPS = {"single": "single", "multi": "multi", "Mth": "monthly", "comm_reg": "comm_reg"}


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(t for t in s.split() if t not in STOP)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:90]


def main() -> int:
    con = duckdb.connect(str(DB))
    con.execute(f"ATTACH '{SNAP}' AS snap (READ_ONLY)")

    # ---------------------------------------------------------------- plaza
    con.execute("DROP TABLE IF EXISTS plaza")
    con.execute("""
        CREATE TABLE plaza AS
        SELECT p.tollplaza_id                                   AS plaza_id,
               trim(p.tollplaza_name)                           AS name,
               nullif(trim(p.nh_no), '')                        AS nh_no,
               nullif(trim(p.state_name), '')                   AS state,
               p.latitude                                       AS lat,
               p.longitude                                      AS lon,
               CAST(p.Chainage AS VARCHAR)                      AS chainage,
               TRY_CAST(regexp_extract(CAST(p.TollableLength AS VARCHAR), '[0-9]+\\.?[0-9]*', 0) AS DOUBLE) AS tollable_length_km,
               TRY_CAST(regexp_extract(CAST(p.Toll_Lane AS VARCHAR), '[0-9]+', 0) AS INTEGER) AS lanes,
               p.tollplaza_type                                 AS plaza_type_id,
               p.TypeOfProject                                  AS project_type,
               p.concessions                                    AS concession_type,
               p.omtcontractorname                              AS concessionaire,
               p.ManagerContractorRepName                          AS contractor_manager,
               nullif(trim(regexp_extract(p.PIU, '''user_name'': ([^,}]+)', 1)), '')                          AS piu,
               nullif(trim(regexp_extract(p.RO, '''user_name'': ([^,}]+)', 1)), '')                           AS ro,
               NULL                             AS local_pass_enabled,
               NULL            AS local_pass_rate,
               p.Emergency_Services                             AS emergency_services,
               p.RestAreas                                     AS rest_areas,
               p.StaticWeighBridge                                    AS weighbridge,
               NULL                                   AS truck_laybys,
               p.NearestHospitals                                      AS hospitals,
               p.NearestPoliceStationName                                 AS police_station,
               p.NearestPoliceStationNo                                   AS police_phone,
               NULL                                     AS nhai_phone,
               CAST(p.DtRateRevision AS VARCHAR)                AS rate_revised_on,
               CAST(p.DtEffectiveRates AS VARCHAR)              AS rates_effective_from,
               p.rate_revision_order                            AS rate_order,
               p.active                                         AS active,
               FALSE                                            AS synthetic,
               lower(regexp_replace(trim(p.tollplaza_name), '[^A-Za-z0-9]+', '-', 'g')) AS slug,
               NULL::VARCHAR                                    AS source_note,
               CAST('2026-09-06' AS DATE)                       AS snapshot_date
        FROM snap.plazas p
    """)
    con.execute("UPDATE plaza SET concessionaire = NULL WHERE trim(concessionaire) IN ('', '-', 'NA', 'N/A')")

    # ---------------------------------------------------------------- alias
    con.execute("DROP TABLE IF EXISTS plaza_alias")
    con.execute("CREATE TABLE plaza_alias (ihmcl_name VARCHAR, plaza_id BIGINT, method VARCHAR, score DOUBLE)")

    masters = con.execute("SELECT plaza_id, name, piu FROM plaza").fetchall()
    by_norm: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for pid, name, piu in masters:
        k = norm(name)
        if k:
            by_norm[k].append((pid, name, piu))
    exact = {k: v[0][0] for k, v in by_norm.items()}
    all_norm = list(by_norm)
    piu_pool: dict[str, list[str]] = defaultdict(list)
    for k, rows in by_norm.items():
        for _, _, piu in rows:
            piu_pool[norm(piu)].append(k)

    names = con.execute("""
        SELECT plaza_name, any_value(piu) FROM (SELECT * FROM read_csv('CLEAN_ETC', header=true)) GROUP BY 1
        UNION
        SELECT plaza_name, any_value(piu) FROM (SELECT * FROM read_csv('CLEAN_PASS', header=true)) GROUP BY 1
        UNION
        SELECT plaza_name, any_value(piu) FROM (SELECT * FROM read_csv('CLEAN_MLFF', header=true)) GROUP BY 1
    """.replace("CLEAN_ETC", str(CLEAN / "ihmcl_etc_monthly.csv"))
       .replace("CLEAN_PASS", str(CLEAN / "ihmcl_pass_monthly.csv"))
       .replace("CLEAN_MLFF", str(CLEAN / "ihmcl_mlff_monthly.csv"))).fetchall()

    rows, synthetic, next_id = [], [], 900001
    synth_by_key: dict[str, int] = {}
    for name, piu in sorted(names):
        k = norm(name)
        if piu and k:
            pt = set(norm(piu).split())
            ck = " ".join(t for t in k.split() if t not in pt)
            if ck:
                k = ck
        pid, method, score = None, "unmatched", 0.0
        if k and k in exact:
            pid, method, score = exact[k], "exact", 100.0
        elif k:
            pool = piu_pool.get(norm(piu), [])
            hit = process.extractOne(k, pool, scorer=fuzz.token_set_ratio, score_cutoff=92) if pool else None
            if hit:
                pid, method, score = by_norm[hit[0]][0][0], "fuzzy_piu", float(hit[1])
            else:
                hit = process.extractOne(k, all_norm, scorer=fuzz.token_set_ratio, score_cutoff=95)
                if hit:
                    pid, method, score = by_norm[hit[0]][0][0], "fuzzy_global", float(hit[1])
        if pid is None:
            if k in synth_by_key:
                pid = synth_by_key[k]
            else:
                pid = next_id
                next_id += 1
                synth_by_key[k] = pid
                synthetic.append((pid, name, piu))
            method = "synthetic"
        rows.append((name, pid, method, round(score, 1)))

    if synthetic:
        con.executemany(
            """INSERT INTO plaza (plaza_id, name, piu, slug, synthetic)
               VALUES (?, ?, ?, ?, TRUE)""",
            [(pid, name, piu, f"{slugify(name)}-{pid}") for pid, name, piu in synthetic],
        )
    con.executemany("INSERT INTO plaza_alias VALUES (?, ?, ?, ?)", rows)

    # ---------------------------------------------------------------- facts
    for tbl, csv, cols in (
        ("monthly_etc", "ihmcl_etc_monthly.csv",
         "month,plaza_name,piu,ro,car_cnt,car_amt,lcv_cnt,lcv_amt,bus_truck_cnt,bus_truck_amt,"
         "axle3_cnt,axle3_amt,axle4_6_cnt,axle4_6_amt,osv_cnt,osv_amt,total_cnt,total_amt"),
        ("monthly_pass", "ihmcl_pass_monthly.csv",
         "month,plaza_name,piu,ro,sj_txn,rj_txn,total_txn"),
        ("monthly_mlff", "ihmcl_mlff_monthly.csv",
         "month,plaza_name,piu,ro,car_cnt,car_amt,annual_pass_cnt,car_enotice_cnt,total_etc_cnt,"
         "total_amt,total_enotice_cnt,enotice_amt_received"),
    ):
        con.execute(f"DROP TABLE IF EXISTS {tbl}")
        con.execute(f"""
            CREATE TABLE {tbl} AS
            SELECT a.plaza_id, c.*
            FROM read_csv('{CLEAN / csv}', header=true, all_varchar=true) c
            LEFT JOIN plaza_alias a ON a.ihmcl_name = c.plaza_name
        """)

    for tbl, num_cols in (
        ("monthly_etc", ["car_cnt","car_amt","lcv_cnt","lcv_amt","bus_truck_cnt","bus_truck_amt",
                          "axle3_cnt","axle3_amt","axle4_6_cnt","axle4_6_amt","osv_cnt","osv_amt",
                          "total_cnt","total_amt"]),
        ("monthly_pass", ["sj_txn","rj_txn","total_txn"]),
        ("monthly_mlff", ["car_cnt","car_amt","annual_pass_cnt","car_enotice_cnt","total_etc_cnt",
                           "total_amt","total_enotice_cnt","enotice_amt_received"]),
    ):
        existing = [r[1] for r in con.execute(f"PRAGMA table_info('{tbl}')").fetchall()]
        for c in num_cols:
            if c in existing and c != "total_amt":
                con.execute(f'ALTER TABLE {tbl} ALTER COLUMN "{c}" TYPE BIGINT USING TRY_CAST("{c}" AS BIGINT)')
        cols = [r[1] for r in con.execute(f"PRAGMA table_info('{tbl}')").fetchall()]
        if "total_amt" in cols:
            con.execute(f"ALTER TABLE {tbl} ALTER COLUMN total_amt TYPE DOUBLE USING TRY_CAST(total_amt AS DOUBLE)")

    # ---------------------------------------------------------------- rates
    con.execute("DROP TABLE IF EXISTS rate")
    parts = []
    for cls, prefix in RATE_COLS.items():
        for suffix, trip in TRIPS.items():
            col = f"{prefix}_{suffix}"
            parts.append(f"""
                SELECT tollplaza_id AS plaza_id, '{cls}' AS vc_class, '{trip}' AS trip_type,
                       TRY_CAST("{col}" AS DOUBLE) AS amount_inr,
                       CAST(DtEffectiveRates AS VARCHAR) AS effective_from
                FROM snap.plazas WHERE TRY_CAST("{col}" AS DOUBLE) > 0
            """)
    con.execute("CREATE TABLE rate AS " + " UNION ALL ".join(parts))

    # ---------------------------------------------------------------- report
    q = lambda s: con.execute(s).fetchone()
    print("plazas", q("SELECT count(*), count(*) FILTER (WHERE synthetic) FROM plaza"))
    print("aliases", con.execute("SELECT method, count(*) FROM plaza_alias GROUP BY 1 ORDER BY 2 DESC").fetchall())
    print("facts", q("SELECT (SELECT count(*) FROM monthly_etc), (SELECT count(*) FROM monthly_pass), (SELECT count(*) FROM monthly_mlff)"))
    print("orphans", q("SELECT count(*) FROM monthly_etc WHERE plaza_id IS NULL"))
    print("rates", q("SELECT count(*), count(DISTINCT plaza_id) FROM rate"))
    # a synthetic plaza with no fact row is a collapsed-name duplicate of one
    # that does have facts; drop those instead of shipping empty records
    con.execute("""
        DELETE FROM plaza
        WHERE synthetic
          AND plaza_id NOT IN (SELECT plaza_id FROM monthly_etc)
          AND plaza_id NOT IN (SELECT plaza_id FROM monthly_pass)
          AND plaza_id NOT IN (SELECT plaza_id FROM monthly_mlff)
    """)
    con.execute("DELETE FROM plaza_alias WHERE plaza_id NOT IN (SELECT plaza_id FROM plaza)")

    con.execute("DETACH snap")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
