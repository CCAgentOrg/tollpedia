#!/usr/bin/env python3
"""Import the TMCC RFP Annexure-B lane counts into plaza_lane_count.

Source: IHMCL RFP for TMCC (2025), Annexure-B, one row per fee plaza with
RO / PIU / plaza name / No. of Lanes. Parsed by collectors/parse_tmcc_annexure.py.
The annexure gives a COUNT OF LANES per plaza, not lane-level detail: direction,
lane type and equipment stay unknown. Tier T1 (hashed government document).

Matching is name-based within the same PIU/RO string where possible; every
verdict is stored so nothing is silently absorbed.
"""
import csv
import pathlib
import re

import duckdb
from rapidfuzz import fuzz, process

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "tollpedia.duckdb"
CSV = ROOT / "data" / "clean" / "plaza_lanes_tmcc.csv"
SRC = "data/raw/ihmcl-atms/RFP-TMCC-2025.pdf"
SRC_SHA = "sha256:see-data/sources.csv"

NOISE = re.compile(r"\b(at\s+)?(fee|toll)\s+plaza|\(.*?\)|\bnh[- ]?\d+[a-z]?\b|\bfee\b", re.I)
STOP = {"plaza", "toll", "fee", "the", "at", "of"}


def norm(s: str) -> str:
    s = NOISE.sub(" ", s or "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s.lower())
    return " ".join(t for t in s.split() if t not in STOP)


def main() -> int:
    rows = list(csv.DictReader(CSV.open()))
    con = duckdb.connect(str(DB))
    con.execute(
        """CREATE OR REPLACE TABLE plaza_lane_count (
               plaza_id BIGINT, lanes INTEGER, direction VARCHAR,
               tmcc_sno INTEGER, tmcc_name VARCHAR, tmcc_ro VARCHAR, tmcc_piu VARCHAR,
               method VARCHAR, score DOUBLE,
               source_doc VARCHAR, source_tier VARCHAR, confidence VARCHAR)"""
    )
    plazas = con.execute(
        "SELECT plaza_id, name, piu, ro FROM plaza WHERE name IS NOT NULL"
    ).fetchall()
    by_norm: dict[str, list[tuple]] = {}
    for p in plazas:
        by_norm.setdefault(norm(p[1]), []).append(p)
    norm_index = {k: v for k, v in by_norm.items()}

    out, verdict = [], {}
    for r in rows:
        n = norm(r["plaza_name"])
        lanes = int(r["lanes"])
        hit, method, score = None, None, None
        cand = norm_index.get(n)
        if cand and len(cand) == 1:
            hit, method, score = cand[0], "name_exact", 100.0
        else:
            pool = cand or []
            if len(pool) > 1:
                same = [p for p in pool if norm(p[2] or "") == norm(r["piu"] or "")
                        or norm(p[3] or "") == norm(r["ro"] or "")]
                pool = same or pool
            if pool:
                hit, method, score = pool[0], "name_dup_piu", 100.0
            else:
                m = process.extract(n, list(norm_index), scorer=fuzz.token_set_ratio,
                                    score_cutoff=92, limit=2)
                if m and (len(m) == 1 or m[0][1] - m[1][1] >= 4):
                    hit = norm_index[m[0][0]][0]
                    method, score = "fuzzy_unique", float(m[0][1])
        verdict[method or "unmatched"] = verdict.get(method or "unmatched", 0) + 1
        out.append((
            hit[0] if hit else None, lanes, "unknown", int(r["sno"]),
            r["plaza_name"], r["ro"], r["piu"],
            method, score, SRC, "T1",
            "confirmed" if method else "unmatched",
        ))
    con.executemany(
        "INSERT INTO plaza_lane_count VALUES (" + ",".join(["?"] * 12) + ")", out
    )
    con.execute(
        """CREATE OR REPLACE TABLE plaza_lane_count_match AS
           SELECT plaza_id, lanes, tmcc_sno, method, score FROM plaza_lane_count"""
    )
    unmatched = [(o[3], o[4], o[5], o[6]) for o in out if o[0] is None]
    un_path = ROOT / "data" / "clean" / "tmcc_lanes_unmatched.csv"
    with un_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tmcc_sno", "plaza_name", "ro", "piu"])
        w.writerows(unmatched)

    ok = [o for o in out if o[0] is not None]
    print(f"{len(out)} TMCC rows · {len(ok)} matched to a plaza · {verdict} · unmatched → {un_path.name}")
    cmp = con.execute(
        """SELECT count(*),
                  count(*) FILTER (WHERE TRY_CAST(p.lanes AS INT) = l.lanes),
                  count(*) FILTER (WHERE TRY_CAST(p.lanes AS INT) > l.lanes),
                  count(*) FILTER (WHERE TRY_CAST(p.lanes AS INT) < l.lanes),
                  round(avg(l.lanes), 1), round(avg(TRY_CAST(p.lanes AS INT)), 1)
           FROM plaza_lane_count l JOIN plaza p USING (plaza_id)
           WHERE TRY_CAST(p.lanes AS INT) IS NOT NULL"""
    ).fetchone()
    print(f"compare vs NHAI Toll_Lane on {cmp[0]} plazas with both: equal {cmp[1]}, "
          f"NHAI>TMCC {cmp[2]}, NHAI<TMCC {cmp[3]}, avg TMCC {cmp[4]} vs NHAI {cmp[5]}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
