#!/usr/bin/env python3
"""Parse the official IHMCL "National Highway (NH) Fee Plazas" register PDF
into data/clean/nh_fee_plazas.csv using x-position column assignment
(pdfplumber), not whitespace guessing.

Columns in the register: S.No | NETC Plaza Code | Fee Plaza Name | State |
District | Section of Highway | National Highway | PIU | Region.

Output keeps the raw tail too, because the PDF's right-hand columns are
clipped at the page width for very long section descriptions; name, state,
district and NETC code are the fields we trust and join on.

Usage: python3 collectors/parse_registry.py [path-to-pdf]
"""
from __future__ import annotations

import csv
import pathlib
import re
import sys

import pdfplumber

ROOT = pathlib.Path(__file__).resolve().parents[1]
PDF = ROOT / "data/raw/nhai/nh-fee-plazas-2026-07.pdf"
OUT = ROOT / "data/clean/nh_fee_plazas.csv"

HEADERS = ["S. No.", "NETC Plaza Code", "Fee Plaza Name", "State", "District",
           "Section of Highway", "National Highway", "PIU", "NHAI Regional Office"]
TOL_Y = 5.0


def header_anchors(words: list[dict]) -> list[tuple[str, float]] | None:
    """Return [(header, x_start), ...] for the table header block."""
    top = None
    for w in words:
        if w["text"] == "NETC":
            top = w["top"]
            break
    if top is None:
        return None
    band = [w for w in words if top - 16 <= w["top"] <= top + 6]
    ws = sorted(band, key=lambda w: (w["x0"], w["top"]))
    anchors, i = [], 0
    for h in HEADERS:
        parts = h.split()
        got = [w["text"] for w in ws[i:i + len(parts)]]
        if got != parts:
            return None
        anchors.append((h, ws[i]["x0"]))
        i += len(parts)
    return anchors if len(anchors) == len(HEADERS) else None


def assign(word: dict, anchors: list[tuple[str, float]]) -> str:
    col = anchors[0][0]
    for name, x in anchors:
        if word["x0"] >= x - 2:
            col = name
    return col


BANDS = [("s_no", 0, 62), ("netc_code", 62, 108), ("name", 108, 232),
         ("state", 232, 276), ("district", 276, 352), ("section", 352, 540),
         ("nh", 540, 596), ("piu", 596, 658), ("ro", 658, 10_000)]


def main() -> int:
    pdf = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else PDF
    rows: list[dict] = []
    with pdfplumber.open(str(pdf)) as doc:
        for page_no, page in enumerate(doc.pages, start=1):
            words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            lines: dict[int, list[dict]] = {}
            for w in words:
                lines.setdefault(int(round(w["top"] / TOL_Y)), []).append(w)
            for key in sorted(lines):
                ws = sorted(lines[key], key=lambda w: w["x0"])
                code = " ".join(w["text"] for w in ws if 62 <= w["x0"] < 108).strip()
                if not re.fullmatch(r"\d{3,6}", code):
                    continue
                rec = {"page": page_no, "netc_code": code}
                for field, lo, hi in BANDS:
                    if field == "netc_code":
                        continue
                    rec[field] = " ".join(w["text"] for w in ws if lo <= w["x0"] < hi).strip()
                rec["s_no"] = rec["s_no"].rstrip(".")
                if rec["name"]:
                    rows.append(rec)

    seen, clean = set(), []
    for r in rows:
        if r["netc_code"] in seen:
            continue
        seen.add(r["netc_code"])
        clean.append(r)
    if not clean:
        raise SystemExit("no rows parsed — column bands need recalibration")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = ["s_no", "netc_code", "name", "state", "district", "section", "nh", "piu", "ro", "page"]
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(clean)
    print(f"{len(clean)} fee plazas -> {OUT}")
    for f in ("state", "district", "section", "nh", "piu", "ro"):
        print(f"  {f:9s} {sum(1 for r in clean if r[f])}/[len]".replace("[len]", str(len(clean))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
