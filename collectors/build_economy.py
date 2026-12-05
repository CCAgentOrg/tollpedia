#!/usr/bin/env python3
"""Build web/economy.json — the money view over IHMCL plaza traffic.

Everything here is derived from notified-rate + ETC transaction reports, so it
can be recomputed by anyone from the same public PDFs.

Outputs (all India, Jan-2025 .. latest month):
  states[]      collection, transactions, plazas, share
  operators[]   concessionaire league table (revenue, plazas, revenue/lane)
  top_plazas[]  revenue leaders with NH, state, per-lane revenue
  mlff[]        pilot plazas with e-notice exposure
  pass          annual-pass share of car crossings
"""
import json
from pathlib import Path

import duckdb

ROOT = Path("/home/workspace/Projects/tollpedia")
DB = ROOT / "data/tollpedia.duckdb"
OUT = ROOT / "web/economy.json"


def main() -> int:
    con = duckdb.connect(str(DB), read_only=True)
    months = [r[0] for r in con.execute("SELECT DISTINCT month FROM monthly_etc ORDER BY 1").fetchall()]

    states = [
        dict(state=s, amt=float(a or 0), cnt=int(c or 0), plazas=int(p))
        for s, a, c, p in con.execute(
            """
            SELECT coalesce(state,'—') s, sum(total_amt) a, sum(total_cnt) c, count(DISTINCT plaza_id) p
            FROM monthly_etc e JOIN plaza p USING (plaza_id)
            GROUP BY 1 ORDER BY a DESC
            """
        ).fetchall()
    ]
    total = sum(x["amt"] for x in states) or 1
    for x in states:
        x["share"] = round(100 * x["amt"] / total, 1)

    operators = [
        dict(name=n, amt=float(a or 0), plazas=int(p), lanes=int(l or 0), per_lane=float(pl or 0))
        for n, a, p, l, pl in con.execute(
            """
            SELECT concessionaire, sum(e.total_amt) a, count(DISTINCT e.plaza_id) p,
                   sum(DISTINCT lanes) l, sum(e.total_amt)/nullif(sum(DISTINCT lanes),0) pl
            FROM monthly_etc e JOIN plaza USING (plaza_id)
            WHERE concessionaire IS NOT NULL
            GROUP BY 1 HAVING sum(e.total_amt) > 0 ORDER BY a DESC LIMIT 40
            """
        ).fetchall()
    ]

    top = [
        dict(id=i, name=n, nh=nh, st=st, conc=c, lanes=l, amt=float(a or 0), cnt=int(cn or 0),
             per_lane=float(a or 0) / l if l else None)
        for i, n, nh, st, c, l, a, cn in con.execute(
            """
            SELECT p.plaza_id, p.name, p.nh_no, p.state, p.concessionaire, p.lanes,
                   sum(e.total_amt) a, sum(e.total_cnt) cn
            FROM monthly_etc e JOIN plaza p USING (plaza_id)
            GROUP BY 1,2,3,4,5,6 ORDER BY a DESC LIMIT 60
            """
        ).fetchall()
    ]

    mlff = [
        dict(month=m, plaza=n, cars=int(c or 0), pass_cnt=int(ap or 0), enotice=int(en or 0),
             etc=int(t or 0), amt=float(a or 0), recovered=float(r or 0))
        for m, n, c, ap, en, t, a, r in con.execute(
            """
            SELECT month, plaza_name, car_cnt, annual_pass_cnt, total_enotice_cnt,
                   total_etc_cnt, total_amt, enotice_amt_received
            FROM monthly_mlff ORDER BY total_amt DESC LIMIT 40
            """
        ).fetchall()
    ]

    pass_rows = con.execute(
        """
        SELECT sum(total_txn), sum(sj_txn) FROM monthly_pass
        """
    ).fetchone()
    car_cnt = con.execute("SELECT sum(car_cnt) FROM monthly_etc").fetchone()[0] or 0

    payload = {
        "months": [str(m)[:7] for m in months],
        "window": {"from": str(months[0])[:7], "to": str(months[-1])[:7], "count": len(months)},
        "total_amt": round(total),
        "total_cnt": int(con.execute("SELECT sum(total_cnt) FROM monthly_etc").fetchone()[0] or 0),
        "states": states,
        "operators": operators,
        "top_plazas": top,
        "mlff": mlff,
        "pass": {
            "txn": int(pass_rows[0] or 0),
            "single_journey": int(pass_rows[1] or 0),
            "car_crossings": int(car_cnt),
            "share_of_car": round(100 * (pass_rows[0] or 0) / car_cnt, 2) if car_cnt else None,
        },
        "sources": [
            {"name": "IHMCL monthly ETC / annual-pass / MLFF reports", "licence": "public government report", "url": "https://ihmcl.co.in/etc-transaction-reports"},
            {"name": "NHAI RajmargYatra plaza master", "licence": "public government service", "url": "https://rajmargyatra.nhai.gov.in/"},
        ],
        "avg_per_txn": round(total / max(1, con.execute("SELECT sum(total_cnt) FROM monthly_etc").fetchone()[0] or 1)),
        "sources": [
            {"id": "ihmcl", "name": "IHMCL monthly ETC / annual-pass / MLFF reports", "url": "https://ihmcl.co.in/etc-transaction-reports", "licence": "public government report"},
            {"id": "rajmargyatra", "name": "NHAI RajmargYatra plaza master", "url": "https://rajmargyatra.nhai.gov.in/", "licence": "public government service"},
        ],
        "caveat": "Collection figures are what IHMCL reports per plaza for ETC/FASTag crossings; they exclude cash/UPI-at-plaza penalties and are not audited NHAI revenue.",
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    print(f"{OUT} {OUT.stat().st_size/1024:.0f} KB · states={len(states)} ops={len(operators)} top={len(top)} mlff={len(mlff)}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
