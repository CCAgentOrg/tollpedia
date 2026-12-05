#!/usr/bin/env python3
"""Fetch IHMCL monthly toll reports through the Indian-vantage node (ocitwo).

ihmcl.co.in sits behind Cloudflare and 403s the Zo sandbox. ocitwo (Oracle
Mumbai) gets 200s, so every download is a two-step: curl on ocitwo, then scp
back into data/raw/ihmcl/.

Files are saved as <YYYY>-<MM>__<basename>.pdf so two URLs with the same
basename but different months never collide.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "ihmcl"
OCITWO = pathlib.Path("/home/workspace/Skills/ocitwo-access/scripts/ocitwo.sh")
BASE = "https://ihmcl.co.in/wp-content/uploads/"
REMOTE = "/tmp/tollpedia_ihmcl"

MONTHS = {
    "jan": "01", "january": "01", "feb": "02", "february": "02", "mar": "03", "march": "03",
    "apr": "04", "april": "04", "may": "05", "jun": "06", "june": "06", "jul": "07",
    "july": "07", "aug": "08", "august": "08", "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10", "nov": "11", "november": "11", "dec": "12", "december": "12",
}


def local_name(url_path: str, year: str) -> str:
    base = pathlib.Path(url_path).name
    stem = base[:-4]
    tokens = re.split(r"[^A-Za-z0-9]+", stem.lower())
    month = None
    file_year = None
    for tok in tokens:
        if tok in MONTHS and month is None:
            month = MONTHS[tok]
        elif tok.isdigit() and len(tok) == 4:
            file_year = tok
    prefix = f"{file_year or year}-{month or '00'}"
    return f"{prefix}__{stem}.pdf"


def main() -> int:
    urls = [u.strip() for u in (ROOT / "scripts" / "_urls_ihmcl.txt").read_text().splitlines() if u.strip()]
    RAW.mkdir(parents=True, exist_ok=True)
    remote_cmds = [f"rm -rf {REMOTE} && mkdir -p {REMOTE}"]
    names = {}
    for path in urls:
        year = path.split("/")[0]
        name = local_name(path, year)
        names[path] = name
        remote_cmds.append(
            f'[ -s {REMOTE}/{name} ] || curl -sfL -m 120 -o {REMOTE}/{name} "{BASE}{path}"'
        )
    subprocess.run([str(OCITWO), "exec", " && ".join(remote_cmds)], check=True)

    tar = f"tar -C {REMOTE} -cf - ."
    with open(RAW / "_ihmcl.tar", "wb") as fh:
        subprocess.run([str(OCITWO), "exec", tar], stdout=fh, check=True)
    subprocess.run(["tar", "-C", str(RAW), "-xf", str(RAW / "_ihmcl.tar")], check=True)
    (RAW / "_ihmcl.tar").unlink()

    got = sorted(p.name for p in RAW.glob("*.pdf"))
    print(f"{len(got)} pdfs in {RAW}")
    missing = [n for n in names.values() if n not in got]
    if missing:
        print("MISSING:", ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
