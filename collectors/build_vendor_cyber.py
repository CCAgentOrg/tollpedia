#!/usr/bin/env python3
"""Score each empanelled SI's *observable* web estate and rank deep-dive candidates.

Inputs (all already hashed in data/sources.csv or produced by vendor_deep_probe.py):
  data/clean/vendor_empanelment.csv   — the 25 SIs IHMCL empanelled (26.04.2024 list)
  data/clean/vendor_estate.json       — A1 probe output (apex headers, TLS, CT, sub hosts)

Output: data/clean/vendor_cyber.csv

Rules baked in:
  * Only facts a plain GET/HEAD on the vendor's own host produced are recorded. Nothing is
    inferred from a banner to a vulnerability, and nothing about plaza software is claimed
    from a corporate website.
  * EOL is computed from the PHP branch the banner advertises, against php.net's published
    support windows, not from patch numbers.
  * `estate_kind` separates operational hosts (mail/webmail/support/erp — where staff
    credentials live) from marketing hosts.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
CL = ROOT / "data" / "clean"
OUT = CL / "vendor_cyber.csv"

# php.net support windows (branch end-of-security-support dates).
PHP_EOL = {
    "5.6": "2018-12-31", "7.0": "2019-01-10", "7.1": "2019-12-01", "7.2": "2020-11-30",
    "7.3": "2021-12-06", "7.4": "2022-11-28", "8.0": "2023-11-26", "8.1": "2025-12-31",
    "8.2": "2026-12-31", "8.3": "2027-12-31", "8.4": "2028-12-31",
}
AS_OF = "2026-12-07"
OPERATIONAL = re.compile(r"(?i)^(mail|webmail|smtp|imap|erp|support|vpn|remote|portal|tmcc|plaza|lan|cms|hrms)\.")


def _key(n: str) -> str:
    """Normalise a company name for joining the two vendor files."""
    for w in ("private", "pvt", "limited", "ltd", "llp", ".", ","):
        n = n.lower().replace(w, " ")
    return " ".join(n.split())


def php_branch(powered: str) -> str:
    m = re.search(r"PHP/(\d+\.\d+)", powered or "")
    return m.group(1) if m else ""


def eol_status(branch: str) -> str:
    if not branch:
        return "n/a"
    end = PHP_EOL.get(branch)
    if not end:
        return "unknown branch"
    return f"EOL since {end}" if end < AS_OF else f"supported to {end}"


def main() -> int:
    emp = {r["vendor"]: r for r in csv.DictReader((CL / "vendor_empanelment.csv").open())}
    estate = {_key(r["vendor"]): r for r in json.loads((CL / "vendor_estate.json").read_text())}

    rows = []
    for vendor, e in emp.items():
        st = estate.get(_key(vendor)) or {}
        host = st.get("host", "")
        apex = st.get("apex") or {}
        web = apex.get("web") or {}
        tls = apex.get("tls") or {}
        ct = st.get("ct") or {}
        subs = st.get("sub") or []

        operational = [s for s in subs if OPERATIONAL.match(s.get("host", ""))]
        live_op = [s for s in operational if (s.get("status") or 999) < 400]

        branch = php_branch(web.get("powered_by", ""))
        missing = sum(
            1
            for k in ("hsts", "csp", "xfo")
            if host and not web.get(k)
        )

        # Exposure score (0-10): only signals that need no exploitation to read.
        score = 0
        reasons = []
        if host:
            score += 1
            if "EOL" in eol_status(branch):
                score += 3
                reasons.append(f"PHP {branch} {eol_status(branch)}")
            if "8.1" == branch:
                score += 1
                reasons.append(f"PHP {branch} EOL within weeks")
            if missing >= 3:
                score += 2
                reasons.append("no HSTS/CSP/X-Frame-Options")
            if tls.get("protocol") in ("TLSv1.0", "TLSv1.1") or tls.get("protocol") is None:
                score += 1
                reasons.append(f"TLS {tls.get('protocol') or 'no handshake'}")
            if live_op:
                score += 3
                reasons.append(
                    "operational host live: " + ",".join(s["host"] for s in live_op)
                )
            if any(s.get("login_form") for s in subs):
                score += 1
                reasons.append("staff-facing login form on a public host")
        else:
            reasons.append("no identifiable web estate (nothing to assess)")

        rows.append(
            {
                "vendor": vendor,
                "empanelled_on": emp[vendor]["empanelled_on"],
                "consortium_partner": emp[vendor]["consortium_partner"],
                "host": host,
                "estate_identified": bool(host),
                "server": web.get("server", ""),
                "powered_by": web.get("powered_by", ""),
                "php_branch": branch,
                "php_eol": eol_status(branch),
                "tls_protocol": tls.get("protocol") or "",
                "tls_issuer": tls.get("issuer", ""),
                "hsts": web.get("hsts", ""),
                "csp": web.get("csp", ""),
                "xfo": web.get("xfo", ""),
                "cookie_flags": web.get("cookie_flags", ""),
                "ct_certs": ct.get("certs", 0),
                "ct_hosts": ct.get("host_count", 0),
                "operational_hosts_live": ";".join(s["host"] for s in live_op),
                "login_forms": sum(1 for s in subs if s.get("login_form")),
                "exposure_score": score,
                "reasons": " | ".join(reasons),
            }
        )

    rows.sort(key=lambda r: (-r["exposure_score"], r["vendor"]))
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    ident = sum(1 for r in rows if r["estate_identified"])
    eol = sum(1 for r in rows if "EOL" in r["php_eol"])
    print(f"{len(rows)} SIs · {ident} with an identifiable estate · {eol} on an EOL PHP branch")
    print(f"{'-' * 76}")
    for r in rows[:10]:
        print(f"{r['exposure_score']:2} {r['vendor'][:44]:44} {r['host'][:24]:24} {r['reasons'][:90]}")
    print(f"\n-> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
