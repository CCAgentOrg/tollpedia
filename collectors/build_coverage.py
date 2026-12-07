#!/usr/bin/env python3
"""Write web/coverage.json — the numbers behind /tollpedia/coverage.

Everything here is computed from data/tollpedia.duckdb so the page cannot drift
from the warehouse. Flagship state toll points are probed by name pattern: if a
future run ever finds one, the page should flip that row from 0 to a count rather
than keep claiming the gap.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
WEB = ROOT / "web"

FLAGSHIP = [
    ("Khalapur", "MH", "MSRDC", "Mumbai–Pune Expressway", ["khalapur"]),
    ("Talegaon / Urse", "MH", "MSRDC", "Mumbai–Pune Expressway", ["talegaon", "urse"]),
    ("Atal Setu / MTHL", "MH", "MMRDA", "Mumbai Trans Harbour Link", ["atal setu", "mthl"]),
    ("Bandra–Worli Sea Link", "MH", "MSRDC", "Sea Link", ["sea link", "bandra-worli", "bandra worli"]),
    ("Jewar", "UP", "YEIDA", "Yamuna Expressway", ["jewar", "yamuna expressway"]),
    ("Samruddhi Mahamarg", "MH", "MSRDC", "Hindu Hrudaysamrat Balasaheb Thackeray Maharashtra Samruddhi Mahamarg", ["samruddhi"]),
    ("Purvanchal Expressway", "UP", "UPEIDA", "Purvanchal Expressway", ["purvanchal"]),
    ("Mumbai entry points (Mulund etc.)", "MH", "MSRDC / MCGM", "LBS Marg / Eastern Express Highway entries", ["mulund", "mumbai entry", "vashi entry", "dahisar entry"]),
]

AUTHORITIES = [
    ("TNRDC", "TN", "2 plazas + rate table by class", "https://www.tnrdc.com/toll-rates/", "200 · HTML table"),
    ("UPEIDA", "UP", "Purvanchal, Bundelkhand, Agra–Lucknow, Ganga expressways", "https://upeida.up.gov.in/", "200 · PDF notices"),
    ("KRDCL", "KA", "state road corridors", "https://krdcl.in/", "200 · HTML + PDF"),
    ("MSRDC", "MH", "Mumbai–Pune Expressway, Samruddhi, 5 Mumbai entry points, Sea Link", "https://msrdc.co.in/", "unresolved from sandbox · retry via ocitwo"),
    ("MPRDC", "MP", "state highways", "", "unprobed"),
    ("GSRDC", "GJ", "state highways", "", "unprobed"),
    ("RSRDC", "RJ", "state highways", "", "unprobed"),
    ("KRFB", "KL", "state roads", "", "unprobed"),
    ("WBHDC / HRBC", "WB", "state highways, Vidyasagar Setu / Howrah", "", "unprobed"),
    ("YEIDA", "UP", "Yamuna Expressway", "", "unprobed"),
    ("CIDCO / MMRDA", "MH", "Sion–Panvel, Atal Setu", "", "unprobed"),
    ("HMDA concessionaires", "TG", "Hyderabad ORR", "", "unprobed"),
    ("State PWD / B&R wings", "PB HR BR OD AS AP TG", "residual state tolls", "", "unprobed"),
]


def main() -> int:
    con = duckdb.connect(str(DB), read_only=True)

    total, coded, reg_only, synth = con.execute(
        "SELECT count(*), count(netc_code), "
        "count(*) FILTER (WHERE identity_method='registry_only'), "
        "count(*) FILTER (WHERE synthetic) FROM plaza"
    ).fetchone()

    identity = dict(
        con.execute(
            "SELECT coalesce(identity_method,'unmatched'), count(*) FROM plaza GROUP BY 1"
        ).fetchall()
    )

    reg_total = con.execute("SELECT count(DISTINCT netc_code) FROM fee_plaza_registry").fetchone()[0]
    reg_covered = con.execute(
        "SELECT count(DISTINCT CAST(netc_code AS VARCHAR)) FROM plaza WHERE netc_code IS NOT NULL"
    ).fetchone()[0]

    months, names = con.execute(
        "SELECT count(DISTINCT month), count(DISTINCT plaza_name) FROM monthly_etc"
    ).fetchone()
    m_from, m_to = con.execute("SELECT min(month), max(month) FROM monthly_etc").fetchone()

    with_rate = con.execute("SELECT count(DISTINCT plaza_id) FROM rate").fetchone()[0]
    with_etc = con.execute("SELECT count(DISTINCT plaza_id) FROM monthly_etc").fetchone()[0]
    with_poi = len(list((WEB / "nearby").glob("*.json")))
    with_coords = con.execute("SELECT count(*) FROM plaza WHERE lat IS NOT NULL").fetchone()[0]

    rates_notified = con.execute("SELECT count(*) FROM rate").fetchone()[0]
    txn = con.execute("SELECT sum(total_cnt), sum(total_amt) FROM monthly_etc").fetchone()
    gap_rows = con.execute(
        """
        SELECT name, state, netc_code FROM fee_plaza_registry r
        WHERE CAST(r.netc_code AS VARCHAR) NOT IN (
            SELECT CAST(netc_code AS VARCHAR) FROM plaza WHERE netc_code IS NOT NULL
        ) ORDER BY state, name
        """
    ).fetchall()

    # register plazas with no notified rate / no ETC month
    no_rate = con.execute(
        """
        SELECT count(*) FROM plaza p WHERE p.netc_code IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM rate r WHERE r.plaza_id = p.plaza_id)
        """
    ).fetchone()[0]

    flagship = []
    for label, state, operator, road, pats in FLAGSHIP:
        where = " OR ".join(["lower(name) LIKE ?"] * len(pats))
        args = [f"%{p}%" for p in pats]
        in_master = con.execute(f"SELECT count(*) FROM plaza WHERE {where}", args).fetchone()[0]
        in_etc = con.execute(
            f"SELECT count(*) FROM monthly_etc WHERE {where.replace('name', 'plaza_name')}", args
        ).fetchone()[0]
        flagship.append(
            {
                "point": label,
                "state": state,
                "operator": operator,
                "road": road,
                "in_master": in_master,
                "in_etc": in_etc,
            }
        )

    acq_total = con.execute("SELECT count(*) FROM plaza").fetchone()[0]
    acq_sourced = con.execute("SELECT count(DISTINCT plaza_id) FROM plaza_acquirer").fetchone()[0]
    acq_current = con.execute("SELECT count(*) FROM plaza_acquirer_current").fetchone()[0]
    acq_changes = con.execute("SELECT count(*) FROM plaza_acquirer_changes").fetchone()[0]
    acq_banks = con.execute("SELECT count(*) FROM acquirer").fetchone()[0]
    lane_any = con.execute(
        """SELECT count(*) FROM plaza p WHERE TRY_CAST(p.lanes AS INT) > 0
           OR EXISTS (SELECT 1 FROM plaza_lane_count l WHERE l.plaza_id = p.plaza_id)"""
    ).fetchone()[0]
    lane_tmcc = con.execute(
        "SELECT count(DISTINCT plaza_id), sum(lanes) FROM plaza_lane_count WHERE plaza_id IS NOT NULL"
    ).fetchone()
    lane_tmcc_rows = con.execute("SELECT count(*) FROM plaza_lane_count").fetchone()[0]
    lane_tmcc_unmatched = con.execute(
        "SELECT count(*) FROM plaza_lane_count WHERE plaza_id IS NULL"
    ).fetchone()[0]
    lane_types = con.execute(
        "SELECT count(*) FROM plaza_lane_count WHERE direction <> 'unknown'"
    ).fetchone()[0]

    lane_tmcc = con.execute("SELECT count(DISTINCT plaza_id) FROM plaza_lane_count WHERE plaza_id IS NOT NULL").fetchone()[0]
    lane_nhai = con.execute("SELECT count(*) FROM plaza WHERE TRY_CAST(lanes AS INT) > 0").fetchone()[0]
    lane_any = con.execute(
        """SELECT count(*) FROM plaza p WHERE TRY_CAST(p.lanes AS INT) > 0
              OR EXISTS (SELECT 1 FROM plaza_lane_count l WHERE l.plaza_id = p.plaza_id)"""
    ).fetchone()[0]
    lane_sum = con.execute(
        """SELECT sum(COALESCE(l.lanes, TRY_CAST(p.lanes AS INT))) FROM plaza p
           LEFT JOIN (SELECT plaza_id, max(lanes) AS lanes FROM plaza_lane_count GROUP BY 1) l
             USING (plaza_id)"""
    ).fetchone()[0]

    con.close()

    payload = {
        "as_of": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "verdict": "National Highways: covered. State roads, expressways, bridges and municipal tolls: not covered.",
        "records": {
            "plaza_records": total,
            "with_coordinates": with_coords,
            "with_netc_code": coded,
            "register_only": reg_only,
            "ihmcl_only": synth,
            "with_rates": with_rate,
            "with_etc_rows": with_etc,
            "with_nearby": with_poi,
        },
        "identity": identity,
        "register": {"codes": reg_total, "codes_present": reg_covered, "codes_without_rate": no_rate},
        "traffic": {
            "months": months,
            "from": m_from,
            "to": m_to,
            "plaza_names": names,
            "crossings": int(txn[0] or 0),
            "collected_inr": round(float(txn[1] or 0)),
        },
        "rates": {"rows": rates_notified},
        "lanes": {
            "plazas_total": total,
            "plazas_with_a_count": lane_any,
            "from_tmcc": lane_tmcc,
            "from_nhai": lane_nhai,
            "lane_sum": int(lane_sum or 0),
            "source": ("IHMCL RFP for TMCC (2025), Annexure-B — one lane count per fee plaza, "
                       "no direction split, no lane type. NHAI plaza master `Toll_Lane` is the fallback."),
            "note": ("A plaza with no count means the count is not published, never that it has no lane."),
        },
        "acquirer": {
            "plazas_total": total,
            "plazas_with_current": acq_current,
            "plazas_with_any_row": acq_sourced,
            "banks_tracked": acq_banks,
            "re_acquisitions_recorded": acq_changes,
            "pending": (f"{acq_total - acq_current} plazas still have no published binding. Seeded from"
                        " acquirer portal captures; fill the rest from IHMCL/NPCI on-boarding records (RTI),"
                        " award/LOA documents, or acquirer FASTag agreements. Every row needs a hashed source."),
            "why": [
                "Each NETC plaza is acquired by an NPCI-certified acquirer bank; plaza code + Acquirer ID are mapped at NPCI (NETC PG §9, Livemint/NPCI clarification).",
                "Re-acquiring is a defined process (NETC PG §9.3) — a plaza's acquirer does change, and the change is recorded by NPCI and the acquirer banks, not published.",
                "IHMCL empanels system integrators and tenders ETC scope per package; it does not publish that register as open data.",
            ],
        },
        "state_gap": flagship,
        "authorities": [
            {"authority": a, "state": s, "covers": c, "url": u, "probe": p}
            for a, s, c, u, p in AUTHORITIES
        ],
        "missing_register": [
            {"name": n, "state": s, "netc_code": str(code)} for n, s, code in gap_rows
        ],
        "why": [
            "IHMCL publishes state tolling only as one national total. The plaza-wise monthly PDFs we parse are NH/MoRTH fee plazas only.",
            "The NHAI master is NHAI's own estate. RajmargYatra's plaza API has no state records.",
            "State tolling is 25+ separate fiefdoms: road corporations, expressway authorities and municipal bodies, each publishing a PDF notice or a single HTML table, some publishing nothing.",
            "Scale is material. Odisha alone runs roughly 42 state-highway toll gates against about 11 NHAI plazas (TOI, Nov 2024). A national map that shows only NH plazas misleads exactly where state tolls dominate.",
        ],
        "rules": [
            "NH fee plazas only — state, municipal and bridge tolls are not in these totals.",
            "/tollpedia/money totals are NH/MoRTH collections only; they are not India's toll revenue.",
            "Any state figure in copy must cite the state authority's own notice, never our aggregate.",
            "A state toll point may sit on a national highway (e.g. Mumbai entry points); operator and network are separate fields.",
        ],
    }

    WEB.mkdir(exist_ok=True)
    out = WEB / "coverage.json"
    out.write_text(json.dumps(payload, indent=1))
    print(f"{out} · {total} records · {reg_covered}/{reg_total} register codes")
    print("state flagship hits:", sum(f["in_master"] + f["in_etc"] for f in flagship))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
