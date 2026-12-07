#!/usr/bin/env python3
"""Score every plaza on a 100-point information-quality rubric.

The rubric answers one question: how much of what a traveller needs to trust
this record do we actually hold, with a source? It rewards evidence we have
(matched identity, notified rates, reported months, coordinates, nearby
services, contract and contact details) and never penalises a plaza for
facility text that NHAI itself does not publish.

Weights (total 100)
  A identity & provenance 25  alias match 10 | nh+state 5 | piu+ro 5 | rate order/date 5
  B money                 25  car single 10 | car monthly 5 | all 4 classes 5 | rates <18 months 5
  C traffic               20  15 * months/22 | latest month reported 5
  D place                 15  coords 5 | lanes 3 (NHAI Toll_Lane or TMCC Annexure-B) | >=3 POI groups 4 | police contact 3
  E contract & admin      15  concessionaire 5 | project+concession type 4 | phone 3 | facilities 3

Grades: A >=85, B >=70, C >=55, D >=40, E <40.
"""
import datetime as dt
import json
import pathlib

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
WEB = ROOT / "web"

SQL = """
CREATE OR REPLACE TABLE plaza_quality AS
WITH base AS (
  SELECT p.*,
         (SELECT max(score) FROM plaza_alias a WHERE a.plaza_id = p.plaza_id) AS alias_score,
         (SELECT method FROM plaza_alias a WHERE a.plaza_id = p.plaza_id
            ORDER BY score DESC, method LIMIT 1) AS alias_method,
         p.identity_method,
         (SELECT count(DISTINCT month) FROM monthly_etc e WHERE e.plaza_id = p.plaza_id) AS months,
         (SELECT max(month) FROM monthly_etc e WHERE e.plaza_id = p.plaza_id) AS last_month,
         (SELECT count(*) FROM rate r WHERE r.plaza_id = p.plaza_id AND r.vc_class = 'car') AS car_rates,
         (SELECT count(DISTINCT vc_class) FROM rate r WHERE r.plaza_id = p.plaza_id) AS classes,
         (SELECT count(*) FROM poi WHERE poi.plaza_id = p.plaza_id) AS poi_n,
         (SELECT count(DISTINCT grp) FROM poi WHERE poi.plaza_id = p.plaza_id) AS poi_groups,
         (SELECT count(*) FROM plaza_police pp WHERE pp.plaza_id = p.plaza_id) AS police_n,
         (SELECT lanes FROM plaza_lane_count lc WHERE lc.plaza_id = p.plaza_id LIMIT 1) AS lanes_tmcc
  FROM plaza p
), scored AS (
  SELECT *,
    CASE COALESCE(identity_method, 'unmatched')
         WHEN 'registry_exact' THEN 10
         WHEN 'registry_fuzzy' THEN 7
         ELSE CASE WHEN synthetic THEN 0 ELSE 4 END END
      AS s_identity,
    CASE WHEN nh_no IS NOT NULL AND state IS NOT NULL THEN 5 ELSE 0 END AS s_geo_admin,
    CASE WHEN piu IS NOT NULL AND ro IS NOT NULL THEN 5 ELSE 0 END AS s_office,
    CASE WHEN rate_order IS NOT NULL OR rate_revised_on IS NOT NULL THEN 5 ELSE 0 END AS s_provenance,
    CASE WHEN car_rates >= 4 THEN 10 WHEN car_rates > 0 THEN 6 ELSE 0 END AS s_car_rate,
    CASE WHEN EXISTS (SELECT 1 FROM rate r WHERE r.plaza_id = base.plaza_id
                      AND r.vc_class='car' AND r.trip_type='monthly') THEN 5 ELSE 0 END AS s_monthly,
    CASE WHEN classes >= 4 THEN 5 WHEN classes > 0 THEN 2 ELSE 0 END AS s_classes,
    CASE WHEN rates_effective_from IS NOT NULL
              AND CAST(rates_effective_from AS TIMESTAMP) >= DATE '2025-05-01' THEN 5 ELSE 0 END AS s_fresh,
    round(15.0 * months / 22.0, 2) AS s_months,
    CASE WHEN last_month = (SELECT max(month) FROM monthly_etc) THEN 5 ELSE 0 END AS s_latest,
    CASE WHEN lat IS NOT NULL AND lon IS NOT NULL THEN 5 ELSE 0 END AS s_coords,
    CASE WHEN COALESCE(lanes_tmcc, lanes) IS NOT NULL AND COALESCE(lanes_tmcc, lanes) > 0 THEN 3 ELSE 0 END AS s_lanes,
    CASE WHEN poi_groups >= 3 THEN 4 WHEN poi_groups > 0 THEN 2 ELSE 0 END AS s_poi,
    CASE WHEN police_station IS NOT NULL OR police_n > 0 THEN 3 ELSE 0 END AS s_police,
    CASE WHEN concessionaire IS NOT NULL THEN 5 ELSE 0 END AS s_conc,
    CASE WHEN project_type IS NOT NULL AND concession_type IS NOT NULL THEN 4 ELSE 0 END AS s_contract,
    CASE WHEN nhai_phone IS NOT NULL OR police_phone IS NOT NULL THEN 3 ELSE 0 END AS s_phone,
    CASE WHEN hospitals IS NOT NULL OR rest_areas IS NOT NULL OR weighbridge IS NOT NULL
         THEN 3 ELSE 0 END AS s_facilities
  FROM base
)
SELECT plaza_id, name, alias_method, months, poi_groups, classes,
  s_identity + s_geo_admin + s_office + s_provenance AS p_identity,
  s_car_rate + s_monthly + s_classes + s_fresh AS p_money,
  round(s_months) + s_latest AS p_traffic,
  s_coords + s_lanes + s_poi + s_police AS p_place,
  s_conc + s_contract + s_phone + s_facilities AS p_admin,
  round(s_identity + s_geo_admin + s_office + s_provenance + s_car_rate + s_monthly + s_classes
        + s_fresh + s_months + s_latest + s_coords + s_lanes + s_poi + s_police
        + s_conc + s_contract + s_phone + s_facilities) AS score,
  list_filter([
    CASE WHEN COALESCE(identity_method,'unmatched') = 'unmatched' THEN 'no NH fee-plaza register match' END,
    CASE WHEN piu IS NULL OR ro IS NULL THEN 'field office missing' END,
    CASE WHEN rate_order IS NULL AND rate_revised_on IS NULL THEN 'rate notification unreferenced' END,
    CASE WHEN car_rates = 0 THEN 'no notified rate' END,
    CASE WHEN classes < 4 THEN 'incomplete vehicle-class grid' END,
    CASE WHEN rates_effective_from IS NULL OR CAST(rates_effective_from AS TIMESTAMP) < DATE '2025-05-01' THEN 'rates possibly stale' END,
    CASE WHEN months = 0 THEN 'no reported traffic' END,
    CASE WHEN lat IS NULL OR lon IS NULL THEN 'no coordinates' END,
    CASE WHEN COALESCE(lanes_tmcc, lanes) IS NULL OR COALESCE(lanes_tmcc, lanes) = 0 THEN 'lane count missing' END,
    CASE WHEN poi_groups < 3 THEN 'thin nearby services' END,
    CASE WHEN police_station IS NULL AND police_n = 0 THEN 'no police contact' END,
    CASE WHEN concessionaire IS NULL THEN 'concessionaire unknown' END,
    CASE WHEN project_type IS NULL OR concession_type IS NULL THEN 'contract type unknown' END,
    CASE WHEN nhai_phone IS NULL AND police_phone IS NULL THEN 'no phone' END
  ], x -> x IS NOT NULL) AS missing
FROM scored
"""


def main() -> int:
    con = duckdb.connect(str(DB))
    con.execute(SQL)
    con.execute("""
        CREATE OR REPLACE TABLE plaza_quality_graded AS
        SELECT *, CASE WHEN score >= 85 THEN 'A' WHEN score >= 70 THEN 'B'
                       WHEN score >= 55 THEN 'C' WHEN score >= 40 THEN 'D' ELSE 'E' END AS grade
        FROM plaza_quality
    """)
    rows = con.execute(
        "SELECT plaza_id, score, grade, p_identity, p_money, p_traffic, p_place, p_admin, missing "
        "FROM plaza_quality_graded ORDER BY plaza_id"
    ).fetchall()
    WEB.mkdir(exist_ok=True)
    (WEB / "quality.json").write_text(json.dumps(
        {str(r[0]): {"s": int(r[1]), "g": r[2], "p": [r[3], r[4], r[5], r[6], r[7]], "m": r[8]}
         for r in rows}, separators=(",", ":")))
    dist = con.execute("SELECT grade, count(*) FROM plaza_quality_graded GROUP BY 1 ORDER BY 1").fetchall()
    avg = con.execute("SELECT round(avg(score)) FROM plaza_quality_graded").fetchone()[0]
    print("grades", dict(dist), "mean", avg)
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
