#!/usr/bin/env python3
"""Extract Annexure-A of the TMCC 2.0 RFP: every NH fee plaza with "No. of Lanes at Fee Plaza".

Source: data/raw/ihmcl-atms/FinalRFPTMCC2.0-Merged-31072026.pdf (IHMCL, 31.07.2026), pages 118+
("All NH Fee Plazas - Approx 1200 currently"). This is the only government document we hold that
gives a lane count per named plaza as a single number, so it is the second source for plaza.lanes
against RajmargYatra's `Toll_Lane` text field.

Layout: five columns (S.No | RO | PIU | Plaza Name | No. of Lanes). A plaza name that does not fit
on one line is drawn as a *prefix* line above its own row, so the words for "Dharampur Danta Toll"
appear before the line carrying "487 Gandhinagar Rajkot Plaza 10". Continuation lines are therefore
attached to the FOLLOWING numbered row, never the previous one.

Output: data/clean/plaza_lanes_tmcc.csv (sno, ro, piu, plaza_name, lanes, page).
Read-only on the PDF; no network.
"""
from __future__ import annotations

import csv
import pathlib
import re

import pdfplumber

ROOT = pathlib.Path(__file__).resolve().parents[1]
PDF = ROOT / "data" / "raw" / "ihmcl-atms" / "FinalRFPTMCC2.0-Merged-31072026.pdf"
OUT = ROOT / "data" / "clean" / "plaza_lanes_tmcc.csv"
SNO = re.compile(r"^\d{1,4}\.?$")
FIRST_PAGE, LAST_PAGE = 115, 170


def header_split(words: list[dict]) -> list[float] | None:
    """Column boundaries from the 'S.No. RO PIU Plaza Name No. of Lanes' header line."""
    lines: dict[int, list[dict]] = {}
    for w in words:
        lines.setdefault(round(w["top"]), []).append(w)
    for top in sorted(lines):
        line = sorted(lines[top], key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in line)
        if "Plaza" in text and "Lanes" in text and "PIU" in text and "S.No" in text:
            xs = []
            for key in ("S.No", "RO", "PIU", "Plaza", "No."):
                hit = next((w["x0"] for w in line if w["text"].startswith(key)), None)
                if hit is None:
                    return None
                xs.append(hit)
            xs.sort()
            return [(xs[i] + xs[i + 1]) / 2 for i in range(len(xs) - 1)]
    return None


def cell(x: float, bounds: list[float]) -> int:
    for i, b in enumerate(bounds):
        if x < b:
            return i
    return len(bounds)


def main() -> int:
    if not PDF.exists():
        raise SystemExit(f"missing {PDF}")
    rows: list[dict] = []
    bounds: list[float] | None = None
    pending: list[str] = []
    with pdfplumber.open(PDF) as doc:
        for pno in range(FIRST_PAGE, min(LAST_PAGE, len(doc.pages)) + 1):
            page = doc.pages[pno - 1]
            text = page.extract_text() or ""
            if not rows and "No. of Lanes" not in text:
                continue
            if rows and "Plaza Name" not in text:
                break
            words = page.extract_words()
            found = header_split(words)
            if found:
                bounds = found
            if not bounds:
                continue
            lines: dict[int, list[dict]] = {}
            for w in words:
                if w["top"] < 60:  # running header
                    continue
                lines.setdefault(round(w["top"]), []).append(w)
            for top in sorted(lines):
                cols: list[list[str]] = [[] for _ in range(5)]
                for w in sorted(lines[top], key=lambda w: w["x0"]):
                    cols[cell(w["x0"], bounds)].append(w["text"])
                sno = "".join(cols[0]).strip()
                ro = " ".join(cols[1]).strip()
                piu = " ".join(cols[2]).strip()
                plaza = " ".join(cols[3]).strip()
                spill = [t for t in cols[4] if not t.replace(".", "").isdigit()]
                if spill:
                    plaza = " ".join(filter(None, [plaza, " ".join(spill)]))
                lanes = "".join(t for t in cols[4] if t.replace(".", "").isdigit()).strip()
                if SNO.match(sno) and ro:
                    name = " ".join(pending + ([plaza] if plaza else [])).strip()
                    pending = []
                    rows.append({"sno": int(sno.rstrip(".")), "ro": ro, "piu": piu,
                                 "plaza_name": name, "lanes": int(lanes) if lanes.isdigit() else None,
                                 "page": pno})
                elif plaza and not sno and lanes.isdigit() and rows:
                    rows[-1]["plaza_name"] = f"{rows[-1]['plaza_name']} {plaza}".strip()
                    if rows[-1]["lanes"] is None:
                        rows[-1]["lanes"] = int(lanes)
                elif plaza and not sno and not ro:
                    pending.append(plaza)
                elif lanes.isdigit() and rows and rows[-1]["lanes"] is None:
                    rows[-1]["lanes"] = int(lanes)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for r in rows:
        if r["lanes"] is not None and not 1 <= r["lanes"] <= 60:
            r["lanes"] = None
    best: dict[int, dict] = {}
    for r in rows:
        cur = best.get(r["sno"])
        if cur is None or (cur["lanes"] is None and r["lanes"] is not None):
            best[r["sno"]] = r
    rows = [best[k] for k in sorted(best)]
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sno", "ro", "piu", "plaza_name", "lanes", "page"])
        w.writeheader()
        w.writerows(rows)
    done = [r for r in rows if r["lanes"]]
    snos = [r["sno"] for r in rows]
    gaps = sorted(set(range(1, max(snos) + 1)) - set(snos)) if snos else []
    print(f"{len(rows)} plaza rows ({len(set(snos))} unique sno), {len(done)} with a lane count -> {OUT}")
    if done:
        print(f"    lanes: min {min(r['lanes'] for r in done)} max {max(r['lanes'] for r in done)}"
              f" sum {sum(r['lanes'] for r in done):,}")
    print(f"    missing sno: {len(gaps)} {gaps[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
