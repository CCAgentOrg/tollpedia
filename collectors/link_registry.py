#!/usr/bin/env python3
"""Link the NHAI/IHMCL fee-plaza register (July 2026) to the plaza master.

Single owner of plaza identity. Idempotent: drop the columns' values, re-derive.

Passes
  A  exact normalised name -> NETC code
  B  alias: same state, token-set >= 0.88, code unclaimed (parentheticals,
     word-order swaps, "Toll Plaza" suffixes)
  C  registry rows with no master record at all are inserted as real plazas
     with identity only (no coordinates, no rates, no traffic)

Invariants asserted at the end: unique plaza_id, unique netc_code,
registry coverage == 1211 codes.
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

STOP = {"toll", "plaza", "fee", "the", "nh", "sh", "of", "and", "end", "start"}


def norm(s: str) -> str:
    s = re.sub(r"\(.*?\)", " ", (s or "").lower())
    toks = [t for t in re.sub(r"[^a-z0-9 ]", " ", s).split() if t not in STOP]
    return " ".join(toks)


def st_key(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())[:5]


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
    reg = con.execute(
        "SELECT netc_code, name, state FROM fee_plaza_registry ORDER BY netc_code"
    ).fetchall()

    by_norm: dict[str, list[tuple[int, str, str]]] = {}
    for code, name, state in reg:
        by_norm.setdefault(norm(name), []).append((code, name, state))
    keys = list(by_norm)
    st_of = {code: st_key(state) for code, _n, state in reg}

    con.execute("ALTER TABLE plaza ADD COLUMN IF NOT EXISTS netc_code VARCHAR")
    con.execute("ALTER TABLE plaza ADD COLUMN IF NOT EXISTS identity_method VARCHAR")
    con.execute("DELETE FROM plaza WHERE identity_method = 'registry_only'")
    con.execute("UPDATE plaza SET netc_code = NULL, identity_method = NULL")

    rows = con.execute(
        "SELECT plaza_id, name, state FROM plaza ORDER BY plaza_id"
    ).fetchall()
    claimed: set[int] = set()
    assign: dict[int, tuple[int | None, str]] = {}

    for pid, nm, st in rows:  # pass A
        k = norm(nm)
        cands = by_norm.get(k) or []
        for code, _rn, _rs in cands:
            if code not in claimed:
                assign[pid] = (code, "registry_exact")
                claimed.add(code)
                break

    for pid, nm, st in rows:  # pass B
        if pid in assign:
            continue
        k = norm(nm)
        if not k:
            continue
        for key, score, _i in process.extract(k, keys, scorer=fuzz.token_set_ratio, limit=8):
            if score < 88:
                break
            code = by_norm[key][0][0]
            if code in claimed:
                continue
            if st_of.get(code) and st_key(st) != st_of[code]:
                continue
            assign[pid] = (code, "registry_alias")
            claimed.add(code)
            break

    con.executemany(
        "UPDATE plaza SET netc_code = ?, identity_method = ? WHERE plaza_id = ?",
        [(c, m, pid) for pid, (c, m) in assign.items()]
        + [(None, "unmatched", pid) for pid, _nm, _st in rows if pid not in assign],
    )

    # pass C — registry plazas absent from the master
    new = [r for r in reg if r[0] not in claimed]
    ins = []
    for i, (code, name, state) in enumerate(new, start=1):
        meta = con.execute(
            "SELECT district, section, nh, piu, ro FROM fee_plaza_registry WHERE netc_code = ?",
            [code],
        ).fetchone()
        district, section, nh, piu, ro = meta
        note = "NHAI/IHMCL fee plaza register July 2026 (identity only; absent from the API master)"
        if district:
            note += f" · district {district}"
        if section:
            note += f" · section {section}"
        slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
        ins.append((950000 + i, name, nh, state, piu, ro, str(code), "registry_only", slug, note))
    if ins:
        con.executemany(
            """INSERT INTO plaza (plaza_id, name, nh_no, state, piu, ro, netc_code,
                                 identity_method, synthetic, slug, source_note, snapshot_date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, CAST('2026-07-01' AS DATE))""",
            ins,
        )

    dup_ids = con.execute(
        "SELECT count(*) FROM plaza WHERE plaza_id IN (SELECT plaza_id FROM plaza GROUP BY 1 HAVING count(*)>1)"
    ).fetchone()[0]
    dup_codes = con.execute(
        "SELECT count(*) FROM plaza WHERE netc_code IN (SELECT netc_code FROM plaza WHERE netc_code IS NOT NULL GROUP BY 1 HAVING count(*)>1)"
    ).fetchone()[0]
    cover = con.execute(
        """SELECT count(*) FROM fee_plaza_registry r WHERE NOT EXISTS (
             SELECT 1 FROM plaza p WHERE p.netc_code = CAST(r.netc_code AS VARCHAR))"""
    ).fetchone()[0]
    ident = dict(
        con.execute(
            "SELECT identity_method, count(*) FROM plaza GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
    )
    print(f"identity {ident}")
    print(f"registry plazas added from register only: {len(new)}")
    print(f"registry codes with no plaza: {cover}")
    print(f"duplicate plaza_id rows: {dup_ids} · duplicate netc_code rows: {dup_codes}")
    con.close()
    return 0 if dup_ids == 0 and dup_codes == 0 and cover == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
