#!/usr/bin/env python3
"""Content-address the whole data build (D23).

Every artifact the site serves, plus the warehouse tables behind it and the
committed source CSVs, is hashed and rolled into one dataset version. The
manifest is written to data/versions/<version>.json (committed — it is the audit
trail, not the data), and web/version.json points at it.

Two builds of the same inputs must produce the same version. That is why
warehouse tables are hashed logically (sorted rows) rather than as DuckDB bytes,
and why build timestamps are stripped from the web JSON before hashing.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "tollpedia.duckdb"
WEB = ROOT / "web"
MANIFEST_DIR = ROOT / "data" / "versions"
MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

VOLATILE_KEYS = {"built", "generated_at", "loaded", "history", "previous"}

TABLES = [
    "plaza",
    "plaza_alias",
    "acquirer",
    "plaza_acquirer",
    "rate",
    "monthly_etc",
    "monthly_pass",
    "monthly_mlff",
    "police",
    "plaza_police",
    "fee_plaza_registry",
    "registry_match",
    "plaza_quality_graded",
    "poi",
]

FILES = ["data/sources.csv", "data/verification.csv"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def table_digest(con, name: str) -> tuple[str, int]:
    rows = con.execute(f"SELECT * FROM {name} ORDER BY ALL").fetchall()
    h = hashlib.sha256()
    for r in rows:
        h.update(("\x1f".join("" if v is None else str(v) for v in r) + "\n").encode())
    return h.hexdigest(), len(rows)


def canon_json(p: pathlib.Path) -> bytes:
    d = json.loads(p.read_text())
    if isinstance(d, dict):
        for k in VOLATILE_KEYS:
            d.pop(k, None)
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def collect(con) -> tuple[str, dict]:
    parts: list[tuple[str, str, int | None]] = []

    for t in TABLES:
        exists = con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [t]
        ).fetchone()[0]
        if not exists:
            continue
        dg, n = table_digest(con, t)
        parts.append((f"table:{t}", dg, n))

    for rel in FILES:
        p = ROOT / rel
        if p.exists():
            parts.append((rel, sha(p.read_bytes()), p.stat().st_size))

    for p in sorted((ROOT / "data" / "clean").glob("*.csv")):
        parts.append((str(p.relative_to(ROOT)), sha(p.read_bytes()), p.stat().st_size))

    for p in sorted(WEB.rglob("*.json")):
        rel = str(p.relative_to(ROOT))
        if rel == "web/version.json":
            continue
        parts.append((rel, sha(canon_json(p)), p.stat().st_size))

    parts.sort(key=lambda x: x[0])
    blob = "\n".join(f"{n}\t{h}" for n, h, _ in parts).encode()
    version = sha(blob)[:16]
    detail = {
        "artifacts": len(parts),
        "tables": sum(1 for n, _, _ in parts if n.startswith("table:")),
        "web_files": sum(1 for n, _, _ in parts if n.startswith("web/")),
        "parts": [{"name": n, "sha256": h, "size_or_rows": s} for n, h, s in parts],
    }
    return version, detail


def write_index(current: dict) -> None:
    order = current.get("history") or []
    mans = {q.stem: json.loads(q.read_text()) for q in MANIFEST_DIR.glob("*.json")}
    ordered = [v for v in order if v in mans] + sorted(v for v in mans if v not in order)
    lines = [
        "# Dataset versions",
        "",
        "One row per content-addressed build (D23, `docs/ENGINEERING.md`). Manifests are immutable;",
        "`web/version.json` points at the current one. A version is a sha256 over every table digest,",
        "every committed CSV and every served JSON payload, so two builds of the same inputs match.",
        "",
        "| version | artifacts | tables | web files | previous |",
        "| --- | --- | --- | --- | --- |",
    ]
    for v in ordered:
        m = mans[v]
        lines.append(
            f"| `{v}` | {m.get('artifacts')} | {m.get('tables')} | {m.get('web_files')} | {m.get('previous') or '—'} |"
        )
    lines.append("")
    (MANIFEST_DIR / "INDEX.md").write_text("\n".join(lines))


def main() -> int:
    con = duckdb.connect(str(DB), read_only=True)
    version, detail = collect(con)
    con.close()

    web_version = WEB / "version.json"
    prior = json.loads(web_version.read_text()) if web_version.exists() else {}
    if prior.get("version") == version and (MANIFEST_DIR / f"{version}.json").exists():
        write_index(prior)
        print(f"unchanged {version} ({detail['artifacts']} artifacts)")
        return 0

    manifest = {
        "version": version,
        "previous": prior.get("version"),
        "algorithm": "sha256 over 'name<TAB>sha256' lines, sorted; json canonicalised, volatile keys dropped",
        **detail,
    }
    (MANIFEST_DIR / f"{version}.json").write_text(json.dumps(manifest, indent=1))

    history = [h for h in (prior.get("history") or []) if h != version]
    web_version.write_text(
        json.dumps(
            {
                "version": version,
                "built": __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                ).replace(microsecond=0).isoformat(),
                "manifest": f"data/versions/{version}.json",
                "artifacts": detail["artifacts"],
                "table_rows": {
                    p["name"].split(":", 1)[1]: p["size_or_rows"]
                    for p in detail["parts"]
                    if p["name"].startswith("table:")
                },
                "history": [version] + history[:19],
            },
            indent=1,
        )
    )
    write_index(json.loads(web_version.read_text()))
    print(f"{version}  {detail['artifacts']} artifacts  {detail['tables']} tables  {detail['web_files']} web files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
