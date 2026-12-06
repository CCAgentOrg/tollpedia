#!/usr/bin/env python3
"""Build the acquirer layer: `acquirer` dimension + `plaza_acquirer` bindings.

Run AFTER link_registry.py — plaza.netc_code must exist, because an RTI/LOA
harvest names plazas by NETC plaza code (the key NPCI maps to an Acquirer ID),
not by our internal plaza_id.

Inputs (both hand-editable, both hashed into the dataset version)
  data/clean/acquirer_members.csv  dimension seed: bank name, short, kind, live flags
  data/clean/plaza_acquirer.csv    bindings: netc_code OR plaza_id, acquirer_name,
                                   valid_from, valid_to, method, evidence_tier,
                                   source_id, note. One row per validity window;
                                   an acquirer change closes the old row and opens
                                   a new one (NETC PG §9.3 re-acquisition).

An empty bindings file is a valid state: it means "no published plaza-wise
acquirer register", never "no acquirer". Rows that cannot be resolved to a plaza
are counted and printed, never silently dropped.
"""
from __future__ import annotations

import pathlib

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
CLEAN = ROOT / "data" / "clean"

METHODS = {
    "netc_onboarding", "reacquire", "loa", "acquirer_agreement",
    "concessionaire_disclosure", "rti", "signage", "acquirer_portal", "netc_merchant_search", "unspecified",
}
TIERS = {"T1", "T2", "T3", "T4"}


def main() -> int:
    con = duckdb.connect(str(DB))

    for view in ("plaza_acquirer_current", "plaza_acquirer_changes", "plaza_acquirer_history"):
        con.execute(f"DROP VIEW IF EXISTS {view}")
    con.execute("DROP TABLE IF EXISTS plaza_acquirer")
    con.execute("DROP TABLE IF EXISTS acquirer")

    con.execute("""
        CREATE TABLE acquirer (
            acquirer_id INTEGER, name VARCHAR, short_name VARCHAR, kind VARCHAR,
            issuer_live BOOLEAN, acquirer_live BOOLEAN, source_id VARCHAR, as_of VARCHAR)
    """)
    members = CLEAN / "acquirer_members.csv"
    if members.exists():
        con.execute(f"""
            INSERT INTO acquirer
            SELECT CAST(row_number() OVER (ORDER BY acquirer_name) AS INTEGER),
                   trim(acquirer_name), NULLIF(trim(short_name), ''), NULLIF(trim(kind), ''),
                   CASE lower(trim(issuer_live)) WHEN 'yes' THEN TRUE WHEN 'true' THEN TRUE
                        WHEN 'no' THEN FALSE WHEN 'false' THEN FALSE END,
                   CASE lower(trim(acquirer_live)) WHEN 'yes' THEN TRUE WHEN 'true' THEN TRUE
                        WHEN 'no' THEN FALSE WHEN 'false' THEN FALSE END,
                   NULLIF(trim(source_id), ''), NULLIF(trim(as_of), '')
            FROM read_csv('{members}', all_varchar=true, header=true)
            WHERE acquirer_name IS NOT NULL AND trim(acquirer_name) <> ''
        """)

    con.execute("""
        CREATE TABLE plaza_acquirer (
            plaza_id BIGINT, acquirer_id INTEGER, valid_from VARCHAR, valid_to VARCHAR,
            method VARCHAR, evidence_tier VARCHAR, source_id VARCHAR, note VARCHAR,
            PRIMARY KEY (plaza_id, valid_from))
    """)

    bindings = CLEAN / "plaza_acquirer.csv"
    # One row per (plaza, window). When two sources claim the same window, keep the
    # more specific one: a per-acquirer portal list beats the shared merchant search.
    PRIORITY = {"acquirer_portal": 0, "netc_onboarding": 0, "reacquire": 0,
                "loa": 1, "acquirer_agreement": 1, "rti": 1, "signage": 2,
                "netc_merchant_search": 3, "unspecified": 4}
    pending: dict[tuple, tuple] = {}
    inserted = unresolved = skipped = conflicts = 0
    if bindings.exists():
        rows = con.execute(f"""
            SELECT netc_code, plaza_id, acquirer_name, valid_from, valid_to,
                   method, evidence_tier, source_id, note
            FROM read_csv('{bindings}', all_varchar=true, header=true)
        """).fetchall()
        by_code = {
            str(r[0]).strip(): r[1]
            for r in con.execute(
                "SELECT netc_code, plaza_id FROM plaza WHERE netc_code IS NOT NULL"
            ).fetchall()
            if r[0] is not None
        }
        known = {str(r[1]).strip().lower(): r[0]
                 for r in con.execute("SELECT acquirer_id, name FROM acquirer").fetchall() if r[1]}
        next_id = (con.execute("SELECT coalesce(max(acquirer_id), 0) FROM acquirer").fetchone()[0] or 0) + 1
        for code, pid, aname, vf, vt, meth, etier, sref, note in rows:
            aname = (aname or "").strip()
            vf = (vf or "").strip()
            if not aname or not vf:
                skipped += 1
                continue
            plaza_id = None
            if pid is not None and str(pid).strip():
                plaza_id = int(str(pid).strip())
            elif code is not None and str(code).strip():
                plaza_id = by_code.get(str(code).strip())
            if plaza_id is None:
                unresolved += 1
                print(f"  unresolved: netc_code={code!r} plaza_id={pid!r} acquirer={aname!r} from={vf}")
                continue
            key = aname.lower()
            if key not in known:
                con.execute("INSERT INTO acquirer (acquirer_id, name) VALUES (?, ?)", [next_id, aname])
                known[key] = next_id
                next_id += 1
            meth = (meth or "unspecified").strip().lower()
            if meth not in METHODS:
                raise SystemExit(f"unknown method {meth!r} — extend METHODS with a citation for it")
            tier = (etier or "T4").strip().upper()
            if tier not in TIERS:
                raise SystemExit(f"unknown evidence tier {tier!r}")
            row = [plaza_id, known[key], vf, ((vt or "").strip() or None), meth, tier,
                   (sref or "").strip(), (note or "").strip() or None]
            seat = (plaza_id, vf)
            pr = PRIORITY.get(meth, 4)
            if seat in pending and pending[seat][0] <= pr:
                conflicts += 1
                continue
            pending[seat] = (pr, row)

    for _seat, (_pr, row) in pending.items():
        con.execute("INSERT INTO plaza_acquirer VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        inserted += 1

    # bindings must point at real plazas; a later registry backfill can add plazas,
    # so re-check rather than trust the insert
    con.execute("DELETE FROM plaza_acquirer WHERE plaza_id NOT IN (SELECT plaza_id FROM plaza)")
    con.execute("""CREATE VIEW plaza_acquirer_current AS
        SELECT plaza_id, acquirer_id, valid_from, method, evidence_tier, source_id
        FROM plaza_acquirer WHERE valid_to IS NULL""")
    con.execute("""CREATE VIEW plaza_acquirer_changes AS
        SELECT plaza_id, acquirer_id, valid_from, valid_to, method, evidence_tier, source_id, note
        FROM plaza_acquirer WHERE valid_to IS NOT NULL ORDER BY plaza_id, valid_from""")
    con.execute("""CREATE VIEW plaza_acquirer_history AS
        SELECT plaza_id, acquirer_id, valid_from, valid_to, method, evidence_tier, source_id, note
        FROM plaza_acquirer ORDER BY plaza_id, valid_from""")

    banks = con.execute("SELECT count(*) FROM acquirer").fetchone()[0]
    bound = con.execute("SELECT count(*) FROM plaza_acquirer").fetchone()[0]
    current = con.execute("SELECT count(*) FROM plaza_acquirer_current").fetchone()[0]
    changes = con.execute("SELECT count(*) FROM plaza_acquirer_changes").fetchone()[0]
    print(f"banks={banks} bindings={bound} current={current} changes={changes} "
          f"inserted={inserted} unresolved={unresolved} skipped={skipped}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
