#!/usr/bin/env python3
"""Parse IHMCL monthly FASTag Annual Pass reports (plaza-wise) into one CSV.

Layout, e.g. data/raw/ihmcl/2026-08__Aug-2026-Annual-Pass-Data.pdf:

    Month-Year Plaza Name   PIU        RO     Sum of QUALIFIED_SJ_TXN  Sum of QUALIFIED_RJ_TXN  Sum of TOTAL_QUALIFIED_TXN
    Aug-26     Arifke Fee Plaza  Ludhiana   Chandigarh   2890   855   3745

SJ = single-journey pass crossings, RJ = return-journey pass crossings.
Columns are read from the right (three integers), then the left block is
split on two-or-more spaces into name / PIU / RO.
"""
import csv
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "ihmcl"
OUT = ROOT / "data" / "clean" / "ihmcl_pass_monthly.csv"

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
TAIL3 = re.compile(r"\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s*$")
ROW = re.compile(r"^\s*([A-Z][a-z]{2})-(\d{2})\s+(.+)$")


def num(s: str) -> int:
    return int(s.replace(",", ""))


def pdf_text(path: pathlib.Path) -> str:
    return subprocess.run(
        ["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True
    ).stdout


def main() -> int:
    rows = []
    files = 0
    for pdf in sorted(RAW.glob("*Annual-Pass-Data*.pdf")):
        text = pdf_text(pdf)
        if "QUALIFIED" not in text.upper():
            continue
        files += 1
        for line in text.splitlines():
            m = ROW.match(line)
            if not m:
                continue
            mon, yy, rest = m.groups()
            if mon.lower() not in MONTHS:
                continue
            t = TAIL3.search(rest)
            if not t:
                continue
            head = rest[: t.start()]
            parts = [p.strip() for p in re.split(r"\s{2,}", head.strip()) if p.strip()]
            if len(parts) < 3:
                parts = [p.strip() for p in head.strip().rsplit(None, 2)]
            if len(parts) < 3:
                continue
            name, piu, ro = parts[0], parts[1], " ".join(parts[2:])
            sj, rj, total = (num(x) for x in t.groups())
            if total != sj + rj:
                continue
            rows.append(
                {
                    "month": f"20{yy}-{MONTHS[mon.lower()]:02d}",
                    "plaza_name": name,
                    "piu": piu,
                    "ro": ro,
                    "sj_txn": sj,
                    "rj_txn": rj,
                    "total_txn": total,
                    "source_file": pdf.name,
                }
            )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    months = sorted({r["month"] for r in rows})
    print(f"{len(rows)} rows from {files} files, months {months[0]}..{months[-1]} ({len(months)}) -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
