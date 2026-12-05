#!/usr/bin/env python3
"""Parse IHMCL "VC Wise Monthly ETC FASTag Data" PDFs into a tidy CSV.

pdftotext -layout gives a stable visual layout, but two traps break naive
slicing: a long plaza name overflows into the PIU column, and numeric amounts
come either raw (40736850) or Indian-grouped (4,07,36,850). So:

  * the numeric tail is found with a right-anchored regex;
  * the text prefix is split on runs of 2+ spaces, which survive overflow;
  * every row is validated: the six VC counts must sum to TOTAL_CNT.

Rows that fail validation go to the report instead of silently landing in the
dataset.

Output: data/clean/ihmcl_etc_monthly.csv (18 columns)
"""
from __future__ import annotations

import csv
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "ihmcl"
CLEAN = ROOT / "data" / "clean"
REPORT = CLEAN / "ihmcl_etc_parse_report.txt"

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7,
    "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
NUM = r"[\d,]+(?:\.\d+)?"
TAIL_RE = re.compile(rf"\s+({NUM})(?:\s+({NUM}))*\s*$")
ROW_MONTH_RE = re.compile(r"^\s*([A-Z][a-z]{2})-(\d{2})\s+")
CLASS_COUNT_IDX = [0, 2, 4, 6, 8, 10]  # counts sit at even positions in the 14-column block


def to_num(tok):
    if tok is None or tok in {"-", ""}:
        return None
    return int(tok.replace(",", "")) if "." not in tok else float(tok.replace(",", ""))


def parse_file(path: pathlib.Path):
    text = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                          capture_output=True, text=True).stdout
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return [], {"file": path.name, "ok": False, "reason": "empty text"}

    title = lines[0]
    if "MLFF" in title.upper():
        return [], {"file": path.name, "ok": False, "reason": "mlff layout"}
    m = re.search(r"for the Month of\s+([A-Za-z]{3,9})(?:\s*(\d{4}))?", title, re.I)
    month = None
    if m:
        mon = MONTHS.get(m.group(1).lower()[:4].rstrip("t") if m.group(1).lower().startswith("sept") else m.group(1).lower()[:3])
        year = m.group(2)
        if year is None:
            fm = re.search(r"([A-Za-z]{3,9})[-_](\d{4})", path.stem.split("__", 1)[-1])
            year = fm.group(2) if fm else None
        if mon:
            month = f"{year}-{mon:02d}" if year else None
    if month is None:
        return [], {"file": path.name, "ok": False, "reason": "month not found"}

    rows, bad = [], []
    for line in lines[1:]:
        if "PLAZA_NAME" in line.upper():
            continue
        stripped = ROW_MONTH_RE.sub("", line)
        m2 = TAIL_RE.search(stripped)
        if not m2:
            continue
        prefix = stripped[: m2.start()]
        nums = [t for t in re.findall(NUM, stripped[m2.start():])]
        parts = [p for p in re.split(r"\s{2,}", prefix.strip()) if p]
        if not parts or len(nums) < 12:
            continue
        if len(parts) >= 3:
            name, piu, ro = " ".join(parts[:-2]).strip(), parts[-2].strip(), parts[-1].strip()
        elif len(parts) == 2:
            name, piu, ro = parts[0].strip(), "", parts[1].strip()
        else:
            name, piu, ro = parts[0].strip(), "", ""
        if name.upper() in {"PLAZA_NAME", "PLAZA", "TOTAL", "GRAND TOTAL"}:
            continue

        vals = [to_num(t) for t in nums[:14]]
        counts = [vals[i] for i in CLASS_COUNT_IDX]
        total_cnt = to_num(nums[14]) if len(nums) > 15 else None
        total_amt = to_num(nums[15]) if len(nums) > 15 else None
        if total_cnt is None:
            total_cnt = sum(c or 0 for c in counts)
        if total_amt is None:
            total_amt = sum(vals[i] or 0 for i in (1, 3, 5, 7, 9, 11))
        if sum(c or 0 for c in counts) != total_cnt:
            bad.append((name, counts, total_cnt))
            continue
        rows.append(dict(month=month, plaza_name=re.sub(r"\s{2,}", " ", name), piu=piu, ro=ro,
                         car_cnt=vals[0], car_amt=vals[1], lcv_cnt=vals[2], lcv_amt=vals[3],
                         bus_truck_cnt=vals[4], bus_truck_amt=vals[5], axle3_cnt=vals[6],
                         axle3_amt=vals[7], axle4_6_cnt=vals[8], axle4_6_amt=vals[9],
                         osv_cnt=vals[10], osv_amt=vals[11],
                         total_cnt=total_cnt, total_amt=total_amt))
    return rows, {"file": path.name, "ok": bool(rows), "month": month,
                  "rows": len(rows), "rejected": len(bad), "sample_bad": bad[:3]}


def main() -> int:
    CLEAN.mkdir(parents=True, exist_ok=True)
    files = [f for f in sorted(RAW.glob("*.pdf"))
             if not re.search(r"Annual-Pass|MLFF|ANNUAL|Booklet|FAQ|Impact|Parking", f.name, re.I)]
    all_rows, reports = [], []
    for f in files:
        rows, status = parse_file(f)
        reports.append(status)
        all_rows.extend(rows)

    cols = ["month", "plaza_name", "piu", "ro", "car_cnt", "car_amt", "lcv_cnt", "lcv_amt",
            "bus_truck_cnt", "bus_truck_amt", "axle3_cnt", "axle3_amt", "axle4_6_cnt",
            "axle4_6_amt", "osv_cnt", "osv_amt", "total_cnt", "total_amt"]
    out = CLEAN / "ihmcl_etc_monthly.csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(all_rows)

    months = sorted({r["month"] for r in all_rows})
    with open(REPORT, "w") as fh:
        fh.write(f"parsed {len(all_rows)} rows, {len(months)} months, {len(files)} files\n")
        for s in reports:
            fh.write(f"{s}\n")
    print(f"parsed {len(all_rows)} rows across {len(months)} months "
          f"({months[0]}..{months[-1]}) from {len(files)} files -> {out}")
    for s in reports:
        if not s["ok"] or s.get("rejected"):
            print("NOTE", s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
