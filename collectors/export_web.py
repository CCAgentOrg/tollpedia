#!/usr/bin/env python3
"""Export the tollpedia warehouse to the compact JSON the zo.space front end reads.

Outputs (web/)
  meta.json        build time, sources, row counts, disclaimers
  plazas.json      one record per plaza: identity, rates, last-month traffic, POI counts
  series/<id>.json monthly ETC / annual-pass / MLFF history for one plaza
  nearby/<id>.json grouped nearby services for one plaza (top N per group)
  nh.json          National Highway index for the corridor view
"""
from __future__ import annotations

import datetime as dt
import ast
import json
import math
import pathlib
import re

import duckdb
from rapidfuzz import fuzz

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
WEB = ROOT / "web"

STAY_OK = re.compile(r"(hotel|lodge|motel|inn|resort|guest|stay|rooms|homestay|dharam|yatri|rest ?house|residency|oyo|treebo|ginger|sarovar|zostel|fabhotel)", re.I)
TIER_RANK = {"₹": 1, "₹₹": 2, "₹₹₹": 3, "₹₹₹₹": 4}
def _dupe(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) < 8 or len(b) < 8:
        return False
    return fuzz.token_set_ratio(a, b) >= 90.0


PS_STOP = {"police", "station", "ps", "thana", "chowki", "the", "distt", "dist", "city"}


def _ps_key(name: str) -> str:
    toks = [t for t in re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split() if t not in PS_STOP]
    return " ".join(toks)


TOP_PER_GROUP = {"stay": 14, "eat": 14, "fuel": 10, "repair": 10, "medical": 10, "money": 6, "supplies": 6}
CLASSES = ["car", "lcv", "bus", "axle4_6"]
TRIPS = ["single", None, "multi", "monthly", "comm_reg"]

TIER3 = ("taj", "oberoi", "itc ", "marriott", "radisson", "hyatt", "leela", "sarovar", "novotel",
         "ramada", "hilton", "holiday inn", "pride", "fortune", "country inn", "justa", "quatre", "citadines")
TIER2 = ("ginger", "lemon tree", "treebo", "keys", "cygnus", "clarion", "best western", "vivanta",
         "gateway", "sterling", "club mahindra", "mayfair", "fern", "zone by", "park plaza", "regenta")
TIER1 = ("oyo", "spot on", "fabhotel", "fab hotel", "zostel", "moustache", "backpacker", "go stops")


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return re.sub(r"-{2,}", "-", s) or "plaza"


def tier(name: str, brand: str) -> int | None:
    n = f"{name or ''} {brand or ''}".lower()
    if any(k in n for k in TIER3):
        return 3
    if any(k in n for k in TIER2):
        return 2
    if any(k in n for k in TIER1):
        return 1
    return None


def corridor_order(rows):
    """Approximate along-the-road order: project each plaza onto the principal
    axis of the NH's plaza coordinates. Good for the mostly-linear NHs, wrong for
    loops - the UI labels it 'approx. order'."""
    if len(rows) < 3:
        for r in rows:
            r["o"] = 0
        return rows
    lats = [r["lat"] for r in rows]
    lons = [r["lon"] for r in rows]
    mlat, mlon = sum(lats) / len(lats), sum(lons) / len(lons)
    sxx = sum((x - mlon) ** 2 for x in lons)
    syy = sum((y - mlat) ** 2 for y in lats)
    sxy = sum((x - mlon) * (y - mlat) for x, y in zip(lons, lats))
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
    dx, dy = math.cos(theta), math.sin(theta)
    for r in rows:
        r["o"] = round((r["lon"] - mlon) * dx + (r["lat"] - mlat) * dy, 4)
    rows.sort(key=lambda r: r["o"])
    for i, r in enumerate(rows):
        r["o"] = i
    return rows


def _staff(v):
    if not v:
        return None
    if not str(v).strip().startswith("["):
        return str(v).strip() or None
    try:
        d = ast.literal_eval(str(v))[0]
    except Exception:
        return None
    bits = [d.get("name_of_user") or d.get("user_name")]
    if d.get("mobile"):
        bits.append(str(d["mobile"]))
    if d.get("email"):
        bits.append(d["email"])
    return " · ".join(b for b in bits if b)


def main() -> int:
    con = duckdb.connect(str(DB), read_only=True)
    WEB.mkdir(exist_ok=True)
    (WEB / "series").mkdir(exist_ok=True)
    (WEB / "nearby").mkdir(exist_ok=True)
    police_by_plaza: dict[int, list] = {}
    for pid_, nm, ph_, d_, la_, lo_ in con.execute(
        "SELECT plaza_id, name, phone, dist_km, lat, lon FROM plaza_police ORDER BY plaza_id, dist_km"
    ).fetchall():
        ent = {"n": nm, "c": "police", "b": None, "d": round(float(d_), 2),
               "p": ph_, "w": None, "q": None, "t": None,
               "lat": round(float(la_), 5), "lon": round(float(lo_), 5)}
        lst = police_by_plaza.setdefault(pid_, [])
        if any(_ps_key(e["n"]) == _ps_key(nm) for e in lst):
            continue
        lst.append(ent)

    lane_tmcc: dict[int, tuple] = {}
    for pid_, ln_, sno_ in con.execute(
        "SELECT plaza_id, lanes, tmcc_sno FROM plaza_lane_count WHERE plaza_id IS NOT NULL"
    ).fetchall():
        lane_tmcc[pid_] = (ln_, sno_)

    plazas = con.execute(
        """
        SELECT plaza_id, name, slug, nh_no, state, lat, lon, piu, ro, lanes, project_type,
               concessionaire, nhai_phone, police_phone, police_station, hospitals, netc_code, identity_method, rest_areas, emergency_services,
               local_pass_rate, rate_revised_on, tollable_length_km
        FROM plaza ORDER BY plaza_id
        """
    ).fetchall()
    cols = [d[0] for d in con.description]

    rates: dict[int, dict] = {}
    for pid, cls0, trip, amt in con.execute("SELECT plaza_id, vc_class, trip_type, amount_inr FROM rate").fetchall():
        cls = "axle4_6" if cls0 == "mav" else cls0
        rates.setdefault(pid, {}).setdefault(cls, {})[trip] = amt

    etc_last = {
        pid: (m, cnt, amt)
        for pid, m, cnt, amt in con.execute(
            """
            SELECT plaza_id, month, sum(total_cnt)::BIGINT, sum(total_amt)::DOUBLE FROM monthly_etc
            GROUP BY 1,2 QUALIFY month = max(month) OVER (PARTITION BY plaza_id)
            """
        ).fetchall()
    }
    pass_last = {
        pid: (tz, sr)
        for pid, tz, sr in con.execute(
            """
            SELECT plaza_id, t, s FROM (
              SELECT plaza_id, month, sum(total_txn)::BIGINT t, sum(sj_txn)::BIGINT s FROM monthly_pass GROUP BY 1,2
            ) QUALIFY month = max(month) OVER (PARTITION BY plaza_id)
            """
        ).fetchall()
    }
    group_counts: dict[int, dict] = {}
    for pid, g, n in con.execute("SELECT plaza_id, grp, count(*) FROM poi GROUP BY 1,2").fetchall():
        group_counts.setdefault(pid, {})[g] = n

    quality = {r[0]: (int(r[1]), r[2]) for r in con.execute(
        "SELECT plaza_id, score, grade FROM plaza_quality_graded").fetchall()}

    quality_full = {r[0]: {"m": r[1], "p": list(r[2:7])} for r in con.execute(
        "SELECT plaza_id, missing, p_identity, p_money, p_traffic, p_place, p_admin FROM plaza_quality_graded").fetchall()}
    out = []
    for row in plazas:
        p = dict(zip(cols, row))
        pid = p["plaza_id"]
        rec = {
            "id": pid,
            "name": (p["name"] or "").strip(),
            "slug": p["slug"] or slugify(p["name"]),
            "nh": (p["nh_no"] or "").strip(),
            "st": p["state"],
            "q": list(quality.get(pid, (0, "E")))[:2],
            "nc": p.get("netc_code"),
            "idm": p.get("identity_method"),
            "qm": (lambda mv: [m for m in (mv if isinstance(mv, list) else str(mv or "").split("|")) if m])(quality_full.get(pid, {}).get("m")),
            "qp": quality_full.get(pid, {}).get("p") or [0, 0, 0, 0, 0],
            "lat": round(float(p["lat"]), 5) if p["lat"] else None,
            "lon": round(float(p["lon"]), 5) if p["lon"] else None,
            "piu": _staff(p["piu"]),
            "ro": _staff(p["ro"]),
            "lanes": (lane_tmcc.get(pid)[0] if lane_tmcc.get(pid) else p["lanes"]),
            "ls": ("tmcc" if lane_tmcc.get(pid) else ("nhai" if p["lanes"] else None)),
            "lane_nhai": p["lanes"],
            "lane_tmcc": lane_tmcc.get(pid, (None, None))[0],
            "ptype": (p["project_type"] or "").strip() or None,
            "conc": p["concessionaire"],
            "ph": p["nhai_phone"],
            "r": {c: [v for v in rates.get(pid, {}).get(c, {}).values()] for c in []},
        }
        r = {}
        for cls in CLASSES:
            d = rates.get(pid, {}).get(cls)
            if not d:
                continue
            r[cls] = [d.get(t) if t else None for t in TRIPS]
        rec["r"] = r
        last = etc_last.get(pid)
        if last:
            rec["t"] = {"m": str(last[0])[:7], "c": int(last[1] or 0), "a": round(float(last[2] or 0))}
        pl = pass_last.get(pid)
        if pl:
            rec["ap"] = int(pl[0] or 0)
        gc = group_counts.get(pid, {})
        if gc:
            rec["poi"] = gc
        rec["lph"] = p["hospitals"]
        if p["police_station"]:
            rec["psn"] = " ".join(str(p["police_station"]).split())
            rec["psp"] = " ".join(str(p["police_phone"] or "").split()) or None
        out.append(rec)

    by_nh: dict[str, list] = {}
    for rec in out:
        if rec["lat"] is None:
            continue
        key = (rec["nh"] or "—").upper().replace("NH", "").strip()
        by_nh.setdefault(key, []).append(rec)
    for key, rows in by_nh.items():
        corridor_order(rows)

    (WEB / "plazas.json").write_text(json.dumps(out, separators=(",", ":")))
    police_pts = con.execute(
        """SELECT p.id, p.name, p.phones[1], round(p.lat, 5), round(p.lon, 5),
                  round(min(pp.dist_km), 2), count(DISTINCT pp.plaza_id)
           FROM police p JOIN plaza_police pp ON pp.police_id = p.id
           WHERE p.lat IS NOT NULL GROUP BY 1,2,3,4,5 ORDER BY 1"""
    ).fetchall()
    (WEB / "police.json").write_text(json.dumps(
        [{"i": r[0][:8], "n": r[1], "p": r[2], "la": r[3], "lo": r[4], "d": r[5], "z": r[6]}
         for r in police_pts], separators=(",", ":")))
    banks = [
        {"id": r[0], "n": r[1], "s": r[2], "k": r[3], "acq": r[4]}
        for r in con.execute(
            "SELECT acquirer_id, name, short_name, kind, acquirer_live FROM acquirer ORDER BY name"
        ).fetchall()
    ]
    bank_name = {b["id"]: b["n"] for b in banks}
    acq_cur = con.execute(
        "SELECT plaza_id, acquirer_id, valid_from, method, evidence_tier FROM plaza_acquirer_current"
    ).fetchall()
    acq_hist = con.execute(
        "SELECT plaza_id, acquirer_id, valid_from, valid_to, method, evidence_tier "
        "FROM plaza_acquirer ORDER BY plaza_id, valid_from"
    ).fetchall()
    total_plazas = con.execute("SELECT count(*) FROM plaza").fetchone()[0]
    sourced = len({r[0] for r in acq_cur})
    acquirer_payload = {
        "generated": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "basis": (
            "NPCI holds the plaza-code to Acquirer-ID binding and IHMCL on-boards each NETC "
            "lane by an acquirer (NETC PG sec. 9). No plaza-wise acquirer register is published; "
            "plazas without an entry are 'not published', never 'no acquirer'."
        ),
        "banks": banks,
        "coverage": {
            "within_master": total_plazas,
            "sourced": sourced,
            "pct": round(100.0 * sourced / total_plazas, 2) if total_plazas else 0.0,
        },
        "plazas": {
            str(r[0]): {"b": bank_name.get(r[1]), "f": r[2], "m": r[3], "t": r[4]} for r in acq_cur
        },
        "changes": {},
    }
    for pid, aid, vf, vt, meth, etier in acq_hist:
        if vt is None:
            continue
        acquirer_payload["changes"].setdefault(str(pid), []).append(
            {"b": bank_name.get(aid), "f": vf, "to": vt, "m": meth, "t": etier}
        )
    (WEB / "acquirer.json").write_text(json.dumps(acquirer_payload, separators=(",", ":")))
    (WEB / "nh.json").write_text(json.dumps([{"nh": k, "n": len(v)} for k, v in sorted(by_nh.items())], separators=(",", ":")))

    series_months = [str(m)[:7] for (m,) in con.execute("SELECT DISTINCT month FROM monthly_etc ORDER BY 1").fetchall()]
    for rec in out:
        pid = rec["id"]
        etc = con.execute(
            """SELECT month, sum(car_cnt), sum(car_amt), sum(lcv_cnt), sum(lcv_amt),
                      sum(bus_truck_cnt), sum(bus_truck_amt), sum(axle3_cnt), sum(axle3_amt),
                      sum(axle4_6_cnt), sum(axle4_6_amt), sum(osv_cnt), sum(osv_amt),
                      sum(total_cnt)::BIGINT, sum(total_amt)::DOUBLE
               FROM monthly_etc WHERE plaza_id=? GROUP BY 1 ORDER BY 1""", [pid]).fetchall()
        if etc:
            names = ["car", "lcv", "bus_truck", "axle3", "axle4_6", "osv"]
            s_ = {"months": [], "cnt": {}, "amt": {}, "tot": []}
            for row in etc:
                m = str(row[0])[:7]
                s_["months"].append(m)
                for i, nm in enumerate(names):
                    s_["cnt"].setdefault(nm, []).append(int(row[1 + 2 * i] or 0))
                    s_["amt"].setdefault(nm, []).append(round(float(row[2 + 2 * i] or 0)))
                s_["tot"].append([int(row[13] or 0), round(float(row[14] or 0))])
            prov = con.execute(
                "SELECT ihmcl_name, method, score FROM plaza_alias WHERE plaza_id=? ORDER BY score DESC LIMIT 1",
                [pid]).fetchone()
            if prov:
                s_["src"] = {"name": prov[0].strip(), "method": prov[1], "score": round(prov[2] or 0)}
            mlff = con.execute(
                "SELECT m.month, sum(m.total_etc_cnt), sum(m.total_amt) FROM monthly_mlff m JOIN plaza_alias a ON lower(a.ihmcl_name)=lower(m.plaza_name) WHERE a.plaza_id=? GROUP BY 1 ORDER BY 1",
                [pid]).fetchall()
            if mlff:
                s_["mlff"] = {str(m)[:7]: [int(c or 0), round(float(a or 0))] for m, c, a in mlff}
            (WEB / "series" / f"{pid}.json").write_text(json.dumps(s_, separators=(",", ":")))

        rows = con.execute(
            """SELECT grp, category, name, brand, dist_km, phones, website, confidence, lat, lon
               FROM poi WHERE plaza_id=? ORDER BY grp, dist_km""", [pid]).fetchall()
        groups: dict[str, list] = {}
        for g, cat, name, brand, d, ph, web_, conf, lat, lon in rows:
            if g == "stay" and not STAY_OK.search(name or ""):
                continue
            t = tier(name, brand)
            groups.setdefault(g, []).append({
                "n": name, "c": cat, "b": brand, "d": round(d, 2),
                "p": ph, "w": web_, "q": round(conf, 2), "t": t,
                "lat": round(lat, 5), "lon": round(lon, 5),
            })
        for g, lst in list(groups.items()):
            if g == "stay":
                lst.sort(key=lambda r: (-TIER_RANK.get(r["t"] or "", 0), r["d"]))
            kept, names = [], []
            for r in lst:
                if any(abs((r["d"] or 9) - (k.get("d") or 0)) < 0.12 for k in kept):
                    continue
                if g == "police":
                    key = _ps_key(r["n"])
                    if any(_ps_key(k.get("n")) == key and abs((r["d"] or 9) - (k.get("d") or 0)) < 3
                           for k in kept):
                        continue
                nm = " ".join((r["n"] or "").lower().split())
                if any(_dupe(nm, k) for k in names):
                    continue
                names.append(nm)
                kept.append(r)
            groups[g] = kept[: TOP_PER_GROUP.get(g, 8)]
        if police_by_plaza.get(pid):
            base = groups.get("police", [])
            extra = []
            for r in police_by_plaza[pid]:
                if any(_ps_key(r["n"]) == _ps_key(b.get("n") or "")
                       or abs((r["d"] or 9) - (b.get("d") or 0)) < 0.3
                       for b in base + extra):
                    continue
                extra.append(r)
            groups["police"] = (base + extra)[:6]
        if groups:
            (WEB / "nearby" / f"{pid}.json").write_text(json.dumps(groups, separators=(",", ":")))

    meta = {
        "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "plazas": len(out),
        "with_rates": sum(1 for r in out if r["r"]),
        "with_poi": len(list((WEB / "nearby").glob("*.json"))),
        "with_police": len(list(police_by_plaza)),
        "with_acquirer": len({r[0] for r in acq_cur}),
        "with_acquirer": len({r[0] for r in acq_cur}),
        "with_acquirer": len(acq_cur),
        "register_plazas": con.execute("SELECT count(*) FROM fee_plaza_registry").fetchone()[0],
        "with_netc": sum(1 for r in out if r.get("nc")),
        "in_register": sum(1 for r in out if r.get("idm", "").startswith("registry")),
        "register_only": sum(1 for r in out if r.get("idm") == "registry_only"),
        "pois": con.execute("SELECT count(*) FROM poi").fetchone()[0],
        "months": series_months,
        "sources": [
            {"id": "ihmcl", "name": "IHMCL monthly ETC / annual-pass / MLFF reports", "url": "https://ihmcl.co.in/etc-transaction-reports", "licence": "public government report"},
            {"id": "rajmargyatra", "name": "NHAI RajmargYatra plaza master (rates, admin, geometry)", "url": "https://rajmargyatra.nhai.gov.in/", "licence": "public government service", "snapshot": "2026-09-06"},
            {"id": "nhai_register", "name": "NHAI/IHMCL National Highway Fee Plazas register (July 2026) — NETC plaza codes", "url": "https://ihmcl.co.in/fee-plazas/", "licence": "public government document"},
            {"id": "overture", "name": "Overture Maps places (ODbL)", "url": "https://overturemaps.org/", "licence": "ODbL 1.0", "release": "2026-11-18.0"},
            {"id": "netc_pg", "name": "NPCI NETC FASTag Procedural Guidelines §9 — plaza on-boarding, off-boarding and re-acquisition by acquirer bank", "url": "https://ihmcl.co.in/wp-content/uploads/2020/12/NETC_PG_V1_7_August2020.pdf", "licence": "public procedural document"},
        ],
        "caveats": [
            "Nearby services are OSM/Overture POIs within 7 km straight-line of the plaza, not a curated directory. Absence is common; nothing here is an endorsement.",
            "Hotel price bands are inferences from brand positioning, not live prices.",
            "Corridor order and rates are per-plaza notified rates; a trip's actual toll is the sum of the plazas crossed, which depends on the route taken.",
            "Plaza acquirer is recorded at NPCI (plaza code + Acquirer ID) and each plaza is on-boarded by an acquirer bank (NETC PG §9). No plaza-wise list is published: a plaza absent from acquirer.json means the binding is not published, never that it has no acquirer.",
        ],
    }
    (WEB / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({k: v for k, v in meta.items() if k != "sources"}, indent=1))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
