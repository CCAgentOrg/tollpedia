#!/usr/bin/env python3
"""Import the NETC monthly-pass merchant search page into `data/clean/plaza_acquirer.csv`.

rajmargyatra.nhai.gov.in/nhai/api/monthlypassredirect serves NPCI's NETC merchant
search (HTML). Its plaza dropdown carries `value="<plazaId>~<acquirerId>"` for every
merchant, so the page itself is the plaza -> acquirer-id register. `tollPlazaSelect.htm`
resolves each acquirer id to the acquirer's portal host (captcha-gated; resolved once
and recorded in ACQUIRERS below).

Capture: data/raw/vendors/acquirer_merchant_search_<source>_<YYYY-MM-DD>.html

Rows land as method `netc_merchant_search`, tier T2, source_id = sha256 of the capture.
Existing bindings for the same plaza+acquirer are kept, not duplicated.
"""
from __future__ import annotations

import csv
import hashlib
import pathlib
import re

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "vendors"
DB = ROOT / "data" / "tollpedia.duckdb"
CLEAN = ROOT / "data" / "clean"
BINDINGS = CLEAN / "plaza_acquirer.csv"
UNMATCHED = CLEAN / "acquirer_merchant_search_unmatched.csv"

COLUMNS = ["netc_code", "plaza_id", "acquirer_name", "valid_from", "valid_to",
           "method", "evidence_tier", "source_id", "note"]

# acquirerId -> (name, portal host). Host is what tollPlazaSelect.htm returned;
# a bank-named host proves the bank, otherwise the operator is named and the
# partner bank is recorded as unidentified.
ACQUIRERS = {
    "700002": ("HDFC Bank", "fastag.hdfcbank.com"),
    "700013": ("Axis Bank", "acquirerportal.axis.bank.in"),
    "720022": ("Kotak Mahindra Bank", "kotaknetcacq-onlinepass.comvision.io"),
    "720026": ("IDBI Bank", "idbi.sprintpays.com"),
    "720030": ("Unidentified acquirer (myfastagnation.co)", "myfastagnation.co"),
    "720036": ("Jio Payments Bank", "jioonlinepass.maximusinfoware.com"),
    "720037": ("Indian Bank", "iblonlinepass.maximusinfoware.com"),
    "720039": ("Airtel Payments Bank", "netcacq.airtelpayments.bank.in"),
    "720041": ("ViaPlus (acquirer processor)", "apbletc.viaplus.com"),
    "720201": ("Hitachi Payments (acquirer processor)", "etcdata.hitachi-payments.com"),
    "720233": ("Unidentified acquirer (onlinepass.maximusinfoware.in)",
               "onlinepass.maximusinfoware.in"),
    "720301": ("ICICI Bank", "acqweb.icici.bank.in"),
    "720303": ("ICICI Bank", "fastagmhlogin.icici.bank.in"),
    "720377": ("IDFC FIRST Bank", "etoll.idfcbank.com"),
    "720532": ("Airtel Payments Bank", "netc-acq.airtelbank.com"),
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def parse_pairs(html: str) -> list[tuple[str, str, str]]:
    m = re.search(r"<select[^>]*select2-single-box[^>]*>(.*?)</select>", html, re.S)
    if not m:
        return []
    out = []
    for pid, aid, name in re.findall(
        r'<option\s+value="(\d+)~(\d+)"\s*>(.*?)</option>', m.group(1), re.S
    ):
        out.append((pid, aid, re.sub(r"\s+", " ", name).strip()))
    return out


def main() -> int:
    captures = sorted(RAW.glob("acquirer_merchant_search_*.html"))
    if not captures:
        print("no data/raw/vendors/acquirer_merchant_search_*.html capture")
        return 1

    con = duckdb.connect(str(DB), read_only=True)
    known = {
        str(code): pid
        for pid, code in con.execute(
            "SELECT plaza_id, netc_code FROM plaza WHERE netc_code IS NOT NULL"
        ).fetchall()
    }
    con.close()

    existing: list[dict] = []
    if BINDINGS.exists():
        with BINDINGS.open(newline="", encoding="utf-8") as fh:
            existing = list(csv.DictReader(fh))

    have = {(r["plaza_id"], r["acquirer_name"]) for r in existing}
    have_sources = {r["source_id"] for r in existing}
    # (plaza, valid_from) is the warehouse primary key: drop any previous rows
    # from this importer's own sources so a re-run re-derives them cleanly.
    mine = {r["source_id"] for r in existing if r["method"] == "netc_merchant_search"}
    existing = [r for r in existing if r["method"] != "netc_merchant_search"]
    have = {(r["plaza_id"], r["acquirer_name"]) for r in existing}
    window = {(r["plaza_id"], r["valid_from"]): r for r in existing}

    added = skipped_known = conflicts = 0
    conflict_rows: list[dict] = []
    unmatched: list[dict] = []
    new_rows: list[dict] = []

    for path in captures:
        source_id = sha256(path)
        month = path.stem.rsplit("_", 1)[-1][:7]
        pairs = parse_pairs(path.read_text(encoding="latin-1"))
        for netc, aid, name in pairs:
            acq_name, host = ACQUIRERS.get(aid, (f"Unidentified acquirer (id {aid})", ""))
            pid = known.get(netc)
            if pid is None:
                unmatched.append({"netc_code": netc, "plaza_name": name,
                                  "acquirer_id": aid, "acquirer": acq_name})
                continue
            if (str(pid), acq_name) in have:
                skipped_known += 1
                continue
            prior = window.get((str(pid), month))
            if prior is not None:
                conflicts += 1
                conflict_rows.append({
                    "plaza_id": str(pid), "netc_code": netc, "plaza_name": name,
                    "valid_from": month, "kept_method": prior["method"],
                    "kept_acquirer": prior["acquirer_name"],
                    "merchant_search_acquirer": acq_name, "acquirer_id": aid,
                })
                continue
            new_rows.append({
                "netc_code": netc,
                "plaza_id": str(pid),
                "acquirer_name": acq_name,
                "valid_from": month,
                "valid_to": "",
                "method": "netc_merchant_search",
                "evidence_tier": "T2",
                "source_id": source_id,
                "note": f"plaza {netc} listed under acquirerId {aid} ({host}) in NETC merchant search",
            })
            have.add((str(pid), acq_name))
            window[(str(pid), month)] = new_rows[-1]
            added += 1

    with BINDINGS.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for row in existing + new_rows:
            w.writerow(row)

    if unmatched:
        with UNMATCHED.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(unmatched[0]))
            w.writeheader()
            w.writerows(unmatched)

    if conflict_rows:
        with CONFLICTS.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(conflict_rows[0]))
            w.writeheader()
            w.writerows(conflict_rows)

    print(f"added={added} already_bound={skipped_known} conflicts={conflicts}"
          f" unmatched={len(unmatched)} -> {BINDINGS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
