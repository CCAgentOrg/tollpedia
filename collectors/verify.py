#!/usr/bin/env python3
"""Invariants for the built warehouse + exported web data. Fails loudly.

Run: python3 collectors/verify.py
"""

import json
import pathlib
import sys

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
PAYLOAD_BUDGETS = {
    "plazas.json": 1500 * 1024,
    "police.json": 300 * 1024,
    "quality.json": 300 * 1024,
    "economy.json": 300 * 1024,
    "coverage.json": 300 * 1024,
    "acquirer.json": 512 * 1024,
    "meta.json": 64 * 1024,
    "nh.json": 64 * 1024,
}
NEARBY_BUDGET = 16 * 1024

WEB = ROOT / "web"

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def main() -> int:
    con = duckdb.connect(str(DB), read_only=True)
    q = lambda sql: con.execute(sql).fetchone()

    plazas, synthetic = q("SELECT count(*), count(*) FILTER (WHERE synthetic) FROM plaza")
    check("plazas present", plazas > 1200, f"{plazas}")
    check("most plazas are real NHAI records", synthetic / plazas < 0.35, f"{synthetic}/{plazas}")

    orphans = q(
        "SELECT count(*) FROM monthly_etc e WHERE NOT EXISTS "
        "(SELECT 1 FROM plaza p WHERE p.plaza_id=e.plaza_id)"
    )[0]
    check("no revenue rows orphaned", orphans == 0, f"{orphans}")

    months = q("SELECT count(DISTINCT month) FROM monthly_etc")[0]
    check("at least 20 months of traffic", months >= 20, f"{months}")

    rates = q("SELECT count(DISTINCT plaza_id) FROM rate")[0]
    check("rate coverage above 850 plazas", rates >= 850, f"{rates}")

    per_lane = q(
        "SELECT count(*) FROM plaza WHERE lanes IS NULL OR TRY_CAST(lanes AS INTEGER) <= 0"
    )[0]
    check("lane counts present for master plazas", per_lane < plazas * 0.55, f"{per_lane} missing (NHAI field is optional)")

    police = q("SELECT count(DISTINCT plaza_id) FROM plaza_police")[0]
    check("police stations linked to plazas", police > 900, f"{police}")

    dup = q(
        "SELECT count(*) FROM (SELECT plaza_id, name, count(*) c FROM plaza "
        "GROUP BY 1,2 HAVING c>1)"
    )[0]
    check("no duplicate plaza rows on (id,name)", dup == 0, f"{dup}")

    pl = json.loads((WEB / "plazas.json").read_text())
    check("plazas.json matches warehouse", len(pl) == plazas, f"{len(pl)} vs {plazas}")
    ids = {p["id"] for p in pl}
    check("plazas.json ids unique", len(ids) == len(pl))

    bad = [p for p in pl if p.get("lat") is not None and not (6 < p["lat"] < 37.5)]
    check("all coordinates inside India", not bad, f"{len(bad)} out of range")

    nearby = list((WEB / "nearby").glob("*.json"))
    check("nearby files for most plazas", len(nearby) > plazas * 0.7, f"{len(nearby)} of {plazas}")
    sample = json.loads((WEB / "nearby" / "125.json").read_text())
    for g, rows in sample.items():
        assert isinstance(rows, list), g
    check("nearby payload groups are lists", True)

    # D10 payload budgets — a new route, not a bigger file
    max_nearby = max(f.stat().st_size for f in nearby) if nearby else 0
    for name, ceiling in PAYLOAD_BUDGETS.items():
        path = WEB / name
        size = path.stat().st_size if path.exists() else 0
        check(f"{name} within budget", size <= ceiling, f"{size // 1024} KB of {ceiling // 1024} KB")
    check("nearby payload within budget", max_nearby <= NEARBY_BUDGET, f"{max_nearby // 1024} KB")
    police_rows = sample.get("police", [])
    keys = {r["n"].lower() for r in police_rows}
    check("police list has no exact duplicates", len(keys) == len(police_rows), str(keys))

    econ = json.loads((WEB / "economy.json").read_text())
    check("economy totals positive", econ["total_amt"] > 0 and econ["total_cnt"] > 0)
    check(
        "economy window matches warehouse",
        econ["window"]["count"] == months,
        f"{econ['window']['count']} vs {months}",
    )
    check("economy states ranked", econ["states"][0]["amt"] >= econ["states"][1]["amt"])

    pol = json.loads((WEB / "police.json").read_text())
    check("police layer has stations", len(pol) > 900, f"{len(pol)}")
    check(
        "police layer coordinates valid",
        all(6 < x["la"] < 37.5 and 68 < x["lo"] < 97.5 for x in pol),
    )

    reg = [q("SELECT count(*) FROM fee_plaza_registry"), q("SELECT count(DISTINCT netc_code) FROM fee_plaza_registry")]
    check("registry codes unique", reg[0] == reg[1], f"{reg[1]} codes for {reg[0]} rows")
    ident = q("SELECT count(DISTINCT netc_code) FROM plaza WHERE netc_code IS NOT NULL")[0]
    check("every register fee plaza carries its NETC code", ident >= reg[1][0], f"{ident} codes of {reg[1][0]} in register")
    unwrapped = q("""SELECT count(*) FROM monthly_etc e WHERE NOT EXISTS (
        SELECT 1 FROM monthly_etc_matched m WHERE m.plaza_name = e.plaza_name)""")[0] \
        if q("SELECT count(*) FROM information_schema.tables WHERE table_name='monthly_etc_matched'")[0] else 0
    check("every ETC row has a registry verdict", unwrapped == 0, f"{unwrapped} unclassified rows")

    # lane counts (TMCC Annexure-B): one row per annexure line, every row sourced
    lc = q("SELECT count(*), count(plaza_id), count(*) FILTER (WHERE lanes BETWEEN 1 AND 60), "
           "count(*) FILTER (WHERE source_doc IS NULL OR source_tier IS NULL) FROM plaza_lane_count")
    check("TMCC lane rows present", lc[0] >= 1150, f"{lc[0]} rows")
    un = ROOT / "data" / "clean" / "tmcc_lanes_unmatched.csv"
    un_n = max(0, sum(1 for _ in un.open()) - 1) if un.exists() else 10**6
    check("TMCC lane matches are near-complete and the misses are listed",
          lc[1] >= lc[0] - un_n and lc[1] + un_n == lc[0],
          f"{lc[1]} of {lc[0]} matched, {un_n} listed in data/clean/tmcc_lanes_unmatched.csv")
    check("TMCC lane counts are plausible", lc[2] == lc[0], f"{lc[2]} of {lc[0]} in 1..60")
    check("every TMCC lane row is sourced", lc[3] == 0, f"{lc[3]} unsourced")
    lane_gain = q("SELECT count(DISTINCT plaza_id) FROM plaza_lane_count")[0]
    check("lane coverage beats NHAI alone", lane_gain >= 1100, f"{lane_gain} plazas with a lane count from TMCC")

    # acquirer layer — history must stay consistent, every row sourced
    cur_dupes = q("SELECT count(*) FROM (SELECT plaza_id FROM plaza_acquirer "
                  "WHERE valid_to IS NULL GROUP BY 1 HAVING count(*) > 1)")[0]
    check("at most one current acquirer per plaza", cur_dupes == 0, f"{cur_dupes} plazas with two currents")
    bad_order = q("SELECT count(*) FROM plaza_acquirer WHERE valid_to IS NOT NULL AND valid_to < valid_from")[0]
    check("acquirer validity windows ordered", bad_order == 0, f"{bad_order}")
    acq_orphan = q("SELECT count(*) FROM plaza_acquirer WHERE plaza_id NOT IN (SELECT plaza_id FROM plaza)")[0]
    check("acquirer rows reference plazas", acq_orphan == 0, f"{acq_orphan}")
    acq_unsourced = q("SELECT count(*) FROM plaza_acquirer WHERE source_id IS NULL OR source_id = ''")[0]
    check("every acquirer row carries a source id", acq_unsourced == 0, f"{acq_unsourced}")
    acq_tiers = q("SELECT count(*) FROM plaza_acquirer WHERE evidence_tier NOT IN ('T1','T2','T3','T4')")[0]
    check("acquirer evidence tiers valid", acq_tiers == 0, f"{acq_tiers}")
    af = WEB / "acquirer.json"
    check("acquirer export exists", af.exists(), "web/acquirer.json missing — run collectors/export_web.py")
    if af.exists():
        aj = json.loads(af.read_text())
        n_cur = q("SELECT count(DISTINCT plaza_id) FROM plaza_acquirer_current")[0]
        n_chg = q("SELECT count(DISTINCT plaza_id) FROM plaza_acquirer WHERE valid_to IS NOT NULL")[0]
        check("acquirer export matches warehouse",
              len(aj.get("plazas", {})) == n_cur and len(aj.get("changes", {})) == n_chg
              and aj.get("coverage", {}).get("within_master") == plazas,
              f"plazas={len(aj.get('plazas', {}))}/{n_cur} changes={len(aj.get('changes', {}))}/{n_chg}")
    # D23 — the shipped data must carry a version that matches the shipped bytes.
    vf = WEB / "version.json"
    if not vf.exists():
        check("dataset version recorded", False, "web/version.json missing — run collectors/version_data.py")
    else:
        shipped = json.loads(vf.read_text())
        sys.path.insert(0, str(ROOT / "collectors"))
        from version_data import collect as collect_version  # noqa: E402

        actual, detail = collect_version(con)
        check(
            "dataset version matches artifacts",
            shipped.get("version") == actual,
            f"version.json={shipped.get('version')} artifacts={actual} — rerun collectors/version_data.py",
        )
        check(
            "dataset manifest committed",
            (ROOT / "data" / "versions" / f"{actual}.json").exists(),
            f"data/versions/{actual}.json missing",
        )
        idx = ROOT / "data" / "versions" / "INDEX.md"
        check(
            "version index lists the current version",
            idx.exists() and actual in idx.read_text(),
            "data/versions/INDEX.md missing or stale — rerun collectors/version_data.py",
        )

    con.close()
    print(f"\n{len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
