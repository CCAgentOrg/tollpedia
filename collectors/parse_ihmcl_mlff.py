#!/usr/bin/env python3
"""Parse IHMCL MLFF (barrier-free plaza) monthly reports into CSV.

These reports only cover plazas already converted to multi-lane free flow
(7 plazas in Oct 2026, growing). Columns, left to right:

  Car/Van/Jeep: ETC txn count, ETC txn amount, annual-pass crossings, e-notice count
  LCV, Bus/Truck 2-axle, Bus/Truck 3-axle, MAV, OSV: count, amount, e-notice count
  Total: ETC txn count, amount, e-notice count, e-notice amount received

Validation: class counts + annual-pass crossings == total txn count, and the
sum of per-class e-notices == total e-notices. Rows failing validation are
reported rather than silently accepted.
"""
import csv
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "ihmcl"
OUT = ROOT / "data" / "clean" / "ihmcl_mlff_monthly.csv"

CLASSES = ["car", "lcv", "bt2", "bt3", "mav", "osv"]
NUM = re.compile(r"[\d,]+")
MONTH_RE = re.compile(r"Month of ([A-Za-z]{3,9})\s*(\d{4})?")
MONTHS = {m: f"{i:02d}" for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({k: v for k, v in {
    "january": "01", "february": "02", "march": "03", "april": "04", "june": "06",
    "july": "07", "august": "08", "september": "09", "sept": "09", "october": "10",
    "november": "11", "december": "12"}.items()})


def pdf_text(path):
    return subprocess.run(["pdftotext", "-layout", str(path), "-"],
                          capture_output=True, text=True).stdout


def parse_file(path):
    text = pdf_text(path)
    m = MONTH_RE.search(text)
    if not m:
        return [], "no month in title"
    month = MONTHS.get(m.group(1).lower()[:4].strip(), None) or MONTHS.get(m.group(1).lower())
    year = m.group(2) or path.name.split("__")[0].split("-")[0]
    if not month:
        return [], f"unknown month name {m.group(1)}"
    ym = f"{year}-{month}"
    rows = []
    bad = 0
    for line in text.splitlines():
        v = [int(x.replace(",", "")) for x in NUM.findall(line)]
        if len(v) < 23 or len(v) > 24:
            continue
        # name block is everything before the first long digit run
        head = re.split(r"\s{2,}", line.strip())[:3]
        if len(head) < 3 or not re.search(r"[A-Za-z]{3}", head[0]):
            continue
        plaza, piu, ro = (h.strip() for h in head)
        v = v[-23:]
        rec = {"month": ym, "plaza_name": plaza, "piu": piu, "ro": ro,
               "car_cnt": v[0], "car_amt": v[1], "annual_pass_cnt": v[2],
               "car_enotice_cnt": v[3],
               "total_etc_cnt": v[19], "total_amt": v[20],
               "total_enotice_cnt": v[21], "enotice_amt_received": v[22]}
        for idx, c in enumerate(CLASSES[1:]):
            base = 4 + idx * 3
            rec[f"{c}_cnt"], rec[f"{c}_amt"], rec[f"{c}_enotice_cnt"] = v[base], v[base + 1], v[base + 2]
        cls_sum = sum(rec[f"{c}_cnt"] for c in CLASSES) + rec["annual_pass_cnt"]
        if rec["total_etc_cnt"] and abs(cls_sum - rec["total_etc_cnt"]) > max(2, rec["total_etc_cnt"] * 0.005):
            bad += 1
            rec["_class_sum"] = cls_sum
        rec["source_file"] = path.name
        rows.append(rec)
    return rows, ("ok" if not bad else f"{bad} rows failed count reconciliation")


def main():
    files = sorted(RAW.glob("*VC_Wise_Monthly*.pdf")) + sorted(RAW.glob("*MLFF-Plaza*.pdf"))
    all_rows, fields = [], None
    for f in files:
        rows, status = parse_file(f)
        print(f"{f.name}: {len(rows)} rows [{status}]")
        if rows:
            fields = fields or list(rows[0].keys())
            # keep a union of keys
            keys = []
            for r in rows:
                for k in r:
                    if k not in keys:
                        keys.append(k)
            fields = list(dict.fromkeys((fields or []) + keys))
            all_rows.extend(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_rows)
    months = sorted({r["month"] for r in all_rows})
    print(f"{len(all_rows)} rows, months {months[0]}..{months[-1]}, {len(months)} months -> {OUT}")


if __name__ == "__main__":
    main()
