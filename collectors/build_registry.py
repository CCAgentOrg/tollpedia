#!/usr/bin/env python3
"""Load the July-2026 NHAI/IHMCL NH fee plaza register and match it against the
plaza names that appear in the monthly ETC reports.

Registry = authoritative identity (NETC plaza code, state, district, section,
NH, PIU, RO). The monthly ETC PDFs only carry a plaza *name*. This script is the
bridge: it records, per name, whether identity is registry-verified (exact),
registry-fuzzy, or unknown.

Tables written to data/tollpedia.duckdb:
  fee_plaza_registry  one row per NETC plaza code
  registry_match      one row per distinct IHMCL plaza name
"""
from __future__ import annotations

import pathlib
import re
import sys

import duckdb
from rapidfuzz import fuzz, process

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
REGISTRY = ROOT / "data" / "clean" / "nh_fee_plazas.csv"

STOP = {
    "toll", "plaza", "fee", "tollplaza", "tol", "the", "on", "at", "of",
    "entry", "exit", "loop", "close", "closed", "main", "nh", "sh",
}


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return " ".join(t for t in s.split() if t not in STOP)


def main() -> int:
    if not REGISTRY.exists():
        raise SystemExit(f"missing {REGISTRY}; run collectors/parse_registry.py")
    con = duckdb.connect(str(DB))

    con.execute("DROP TABLE IF EXISTS fee_plaza_registry")
    con.execute(
        """
        CREATE TABLE fee_plaza_registry AS
        SELECT CAST(netc_code AS BIGINT) AS netc_code, name, state, district,
               section, nh, piu, ro
        FROM read_csv(?, header=true, columns={
            's_no':'VARCHAR','netc_code':'VARCHAR','name':'VARCHAR','state':'VARCHAR',
            'district':'VARCHAR','section':'VARCHAR','nh':'VARCHAR','piu':'VARCHAR',
            'ro':'VARCHAR','page':'VARCHAR'})
        """,
        [str(REGISTRY)],
    )
    reg = con.execute("SELECT netc_code, name, state FROM fee_plaza_registry").fetchall()

    by_norm: dict[str, list[tuple[int, str, str]]] = {}
    for code, name, state in reg:
        by_norm.setdefault(norm(name), []).append((code, name, state))
    all_norm = list(by_norm)

    names = [
        r[0]
        for r in con.execute(
            "SELECT DISTINCT plaza_name FROM monthly_etc ORDER BY 1"
        ).fetchall()
    ]

    out = []
    for nm in names:
        k = norm(nm)
        if k in by_norm:
            code, rname, rstate = by_norm[k][0]
            out.append((nm, code, rname, rstate, "exact", 100.0))
            continue
        hit = process.extractOne(k, all_norm, scorer=fuzz.token_set_ratio, score_cutoff=88)
        if hit:
            cand = by_norm[hit[0]][0]
            out.append((nm, cand[0], cand[1], cand[2], "fuzzy", float(hit[1])))
        else:
            out.append((nm, None, None, None, "unmatched", 0.0))

    con.execute("DROP TABLE IF EXISTS registry_match")
    con.execute(
        """CREATE TABLE registry_match (ihmcl_name VARCHAR, netc_code BIGINT,
           registry_name VARCHAR, registry_state VARCHAR, method VARCHAR, score DOUBLE)"""
    )
    con.executemany("INSERT INTO registry_match VALUES (?, ?, ?, ?, ?, ?)", out)

    counts = dict(con.execute(
        "SELECT method, count(*) FROM registry_match GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall())
    months = con.execute("SELECT count(DISTINCT month) FROM monthly_etc").fetchone()[0]
    latest = con.execute("SELECT max(month) FROM monthly_etc").fetchone()[0]
    latest_rows = con.execute(
        "SELECT count(DISTINCT plaza_name) FROM monthly_etc WHERE month = ?", [latest]
    ).fetchone()[0]
    unmatched_latest = con.execute(
        """SELECT count(DISTINCT e.plaza_name) FROM monthly_etc e
           JOIN registry_match m ON m.ihmcl_name = e.plaza_name
           WHERE e.month = ? AND m.method = 'unmatched'""",
        [latest],
    ).fetchone()[0]
    registry_unseen = con.execute(
        """SELECT count(*) FROM fee_plaza_registry r
           WHERE NOT EXISTS (SELECT 1 FROM registry_match m
                             WHERE m.netc_code = r.netc_code AND m.method <> 'unmatched')"""
    ).fetchone()[0]

    print(f"registry {len(reg)} plazas · IHMCL names {len(names)} over {months} months")
    print(f"  match methods {counts}")
    print(f"  latest month {latest}: {latest_rows} names, {unmatched_latest} unmatched")
    print(f"  registry plazas with no ETC row ever: {registry_unseen}")

    # ---- attach the authoritative NETC code to the plaza master -----------
    con.execute("ALTER TABLE plaza ADD COLUMN IF NOT EXISTS netc_code VARCHAR")
    con.execute("ALTER TABLE plaza ADD COLUMN IF NOT EXISTS identity_method VARCHAR")
    rows = con.execute("SELECT plaza_id, name, state FROM plaza ORDER BY plaza_id").fetchall()
    reg = con.execute("SELECT netc_code, name, state FROM fee_plaza_registry").fetchall()
    by_norm = {}
    for code, nm, _st in reg:
        by_norm.setdefault(norm(nm), code)
    keys = list(by_norm)
    claimed: set[int] = set()
    updates = []
    # pass 1 — exact, then strict fuzzy (>=92)
    for pid, nm, st in rows:
        k = norm(nm)
        if k in by_norm:
            updates.append((by_norm[k], "registry_exact", pid))
            claimed.add(by_norm[k])
            continue
        if k and keys:
            hit = process.extractOne(k, keys, scorer=fuzz.token_set_ratio, score_cutoff=92)
            if hit:
                updates.append((by_norm[hit[0]], "registry_fuzzy", pid))
                claimed.add(by_norm[hit[0]])
                continue
        updates.append((None, "unmatched", pid))
    # pass 2 — alias-aware retry for the leftovers: the registry name differs only by a
    # parenthetical suffix ("(Toll)", "(End Of Durg Bypass)") or a word order swap.
    # Accept at >=88 only when the NETC code is unclaimed and the state agrees.
    st_norm = {}
    for code, nm, st in reg:
        st_norm.setdefault(code, re.sub(r"[^a-z]", "", (st or "").lower())[:6])
    for i, (pid, nm, st) in enumerate(rows):
        if updates[i][0] is not None:
            continue
        k = norm(nm)
        if not k:
            continue
        cands = process.extract(k, keys, scorer=fuzz.token_set_ratio, limit=5)
        for key, score, _idx in cands:
            code = by_norm[key]
            if score < 88 or code in claimed:
                continue
            if st_norm.get(code) and re.sub(r"[^a-z]", "", (st or "").lower())[:4] != st_norm[code][:4]:
                continue
            updates.append((code, "registry_alias", pid))
            claimed.add(code)
            break
        else:
            updates[i] = (None, "unmatched", pid)
    con.executemany("UPDATE plaza SET netc_code = ?, identity_method = ? WHERE plaza_id = ?", updates)

    # ---- registry rows with no API-master record at all: add them ----------
    # These are real fee plazas that exist in the July-2026 NHAI/IHMCL register but are
    # absent from the RajmargYatra master we snapshotted. No coordinates, no rates —
    # identity only, and marked as such.
    con.execute("DELETE FROM plaza WHERE identity_method = 'registry_only'")
    con.execute("DROP TABLE IF EXISTS plaza_registry_only")
    con.execute(
        """
        CREATE TABLE plaza_registry_only AS
        SELECT r.netc_code, r.name, r.state, r.district, r.section, r.nh, r.piu, r.ro
        FROM fee_plaza_registry r
        WHERE CAST(r.netc_code AS VARCHAR) NOT IN (
            SELECT netc_code FROM plaza WHERE netc_code IS NOT NULL)
        ORDER BY r.netc_code
        """
    )
    rows_new = con.execute(
        "SELECT netc_code, name, state, district, section, nh, piu, ro FROM plaza_registry_only"
    ).fetchall()
    n_new = len(rows_new)
    ins = []
    for i, (code, name, state, district, section, nh, piu, ro) in enumerate(rows_new, start=1):
        slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
        note = "NHAI/IHMCL fee plaza register July 2026 (identity only; not in API master)"
        if district:
            note += f" · district {district}"
        if section:
            note += f" · section {section}"
        ins.append((950000 + i, name, nh, state, piu, ro, str(code), "registry_only", slug, note))
    if ins:
        con.executemany(
            """INSERT INTO plaza (plaza_id, name, nh_no, state, piu, ro, netc_code,
                                 identity_method, synthetic, slug, source_note, snapshot_date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, DATE '2026-07-01')""",
            ins,
        )
    print(f"  registry-only plazas added: {n_new}")
    con.execute(
        """
        UPDATE plaza SET netc_code = NULL, identity_method = 'unmatched'
        WHERE plaza_id IN (
            SELECT plaza_id FROM (
                SELECT plaza_id, netc_code,
                       row_number() OVER (
                         PARTITION BY netc_code
                         ORDER BY (identity_method = 'registry_exact') DESC, plaza_id) AS rn
                FROM plaza WHERE netc_code IS NOT NULL)
            WHERE rn > 1)
        """
    )


    return 0


if __name__ == "__main__":
    sys.exit(main())
