#!/usr/bin/env python3
"""Write data/sources.csv — sha256 + size + origin for every raw document the
warehouse is built from. Every fact row in the warehouse carries a source_file
name; this manifest is what makes that name checkable.

Run after collectors/fetch_ihmcl.py and any manual official drop into
data/raw/nhai/ or data/raw/vendors/.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "sources.csv"

URLS = {
    "ihmcl": "https://ihmcl.co.in/reports/ (monthly VC-wise ETC, annual-pass and MLFF PDFs)",
    "nhai": "official drop (see docs/PROVENANCE.md)",
    "vendors": "IHMCL empanelment documents (RFE, empanelled-SI list) — see docs/VENDORS.md",
}

OFFICIAL = {
    "nh-fee-plazas-2026-07.pdf": "https://ihmcl.co.in/nh-toll-plaza/ — National Highway (NH) Fee Plazas register, July 2026",
    "state-plaza-scheme-2026-05.pdf": "https://ihmcl.co.in/ (state highway / other-gauges fee plaza listing, if published)",
    "pib-2287760.html": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2287760 — MoRTH, Lok Sabha reply on FASTag, Annual Pass, FY26-27 pricing",
    "pib-2220128.html": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2220128 — MoRTH, FASTag daily averages FY2025-26 (till Dec 2025)",
}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    rows = []
    for folder in ("ihmcl", "nhai", "vendors"):
        d = RAW / folder
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file():
                continue
            rows.append(
                {
                    "source_file": f.relative_to(RAW).as_posix(),
                    "tier": "T1-official-document",
                    "publisher": "IHMCL" if folder == "ihmcl" else "NHAI/MoRTH/PIB",
                    "bytes": f.stat().st_size,
                    "sha256": sha256(f),
                    "url": OFFICIAL.get(f.name, URLS[folder]),
                    "hashed_on": dt.date.today().isoformat(),
                }
            )
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} source documents -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
