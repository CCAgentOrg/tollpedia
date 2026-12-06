#!/usr/bin/env python3
"""Import acquirer-portal plaza lists into `data/clean/plaza_acquirer.csv`.

An acquirer bank's NETC acquiring portal exposes the plazas it onboards
(`fetch-plaza-list`, keyed by NETC plaza code). A capture is a JSON response
plus a `.meta.json` sidecar naming the acquirer:

    data/raw/vendors/acquirer_portal_<slug>_<YYYY-MM-DD>.json
    data/raw/vendors/acquirer_portal_<slug>_<YYYY-MM-DD>.meta.json

Each plaza becomes one open binding (valid_from = capture month, valid_to NULL)
with method `acquirer_portal`, tier T2, source_id = sha256 of the capture.
Re-running is idempotent: rows carrying the same source_id are replaced.

Unresolved codes are written to `data/clean/acquirer_portal_unmatched.csv` for
crosswalk into the register — never dropped silently.
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "vendors"
CLEAN = ROOT / "data" / "clean"
BINDINGS = CLEAN / "plaza_acquirer.csv"
UNMATCHED = CLEAN / "acquirer_portal_unmatched.csv"

COLUMNS = ["netc_code", "plaza_id", "acquirer_name", "valid_from", "valid_to",
           "method", "evidence_tier", "source_id", "note"]

TEST_CODE = re.compile(r"^(PLZ\d*|0{2}\d+)$")


def main() -> int:
    captures = sorted(p for p in RAW.glob("acquirer_portal_*.json") if not p.name.endswith(".meta.json"))
    if not captures:
        print("no captures under data/raw/vendors/acquirer_portal_*")
        return 0

    existing = []
    if BINDINGS.exists():
        with BINDINGS.open(newline="", encoding="utf-8") as fh:
            existing = [r for r in csv.DictReader(fh)]

    added = unresolved_rows = 0
    seen_sources = set()
    new_rows: list[dict] = []
    unmatched: list[dict] = []

    for path in captures:
        meta_path = path.with_suffix(".meta.json")
        if not meta_path.exists():
            print(f"SKIP {path.name}: no .meta.json sidecar")
            continue
        meta = json.loads(meta_path.read_text())
        acquirer = meta["acquirer"]
        captured = meta["captured_at"]
        src = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        seen_sources.add(src)

        payload = json.loads(path.read_text())
        rows = payload.get("data") or payload
        for r in rows:
            code = str(r.get("plazaId", "")).strip()
            name = str(r.get("plazaName", "")).strip()
            if not code:
                continue
            if TEST_CODE.match(code):
                unmatched.append({"netc_code": code, "portal_name": name,
                                  "reason": "test_entry", "acquirer": acquirer,
                                  "captured_at": captured})
                continue
            new_rows.append({
                "netc_code": code,
                "plaza_id": "",
                "acquirer_name": acquirer,
                "valid_from": captured[:7],
                "valid_to": "",
                "method": "acquirer_portal",
                "evidence_tier": "T2",
                "source_id": src,
                "note": f"portal fetch-plaza-list as '{name}'",
            })
            added += 1

    kept = [r for r in existing if r.get("source_id") not in seen_sources]
    merged = kept + new_rows

    with BINDINGS.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in merged:
            w.writerow({c: r.get(c, "") for c in COLUMNS})

    if unmatched:
        with UNMATCHED.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["netc_code", "portal_name", "reason",
                                               "acquirer", "captured_at"])
            w.writeheader()
            w.writerows(unmatched)

    print(f"captures={len(captures)} rows_added={added} kept={len(kept)} "
          f"written={len(merged)} flagged={len(unmatched)}")
    print("next: python3 collectors/build_all.py ... build_acquirer.py, then check "
          "build_acquirer's unresolved count for codes outside the register")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
