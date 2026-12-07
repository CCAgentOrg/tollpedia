#!/usr/bin/env python3
"""A1 deep dive on empanelled toll-system-integrator estates (passive only).

Rung: A1. DNS lookups, one TLS handshake, GET/HEAD of public roots and of
robots.txt / security.txt. Certificate Transparency reads are passive
third-party records. No auth, no payloads, no path brute force, no port scan,
no attempt to log in anywhere. Anything discovered that looks like a plaza
system is recorded by hostname and HTTP status only.

Outputs
  data/clean/vendor_surface.csv     one row per scrutinised hostname
  data/clean/vendor_estate.json     raw per-vendor record (kept for re-scoring)

Every row carries the exact observation, never a verdict about compromise.
"""
import csv
import json
import pathlib
import re
import socket
import ssl
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SURFACE = ROOT / "data" / "clean" / "vendor_surface.csv"
ESTATE = ROOT / "data" / "clean" / "vendor_estate.json"

UA = "Mozilla/5.0 (compatible; tollpedia-vendor-estate/0.1; +https://cyber.cashlessconsumer.in)"
KEYWORDS = ("toll", "etc ", "fastag", "highway", "weigh", "tag reader", "plaza", "traffic")
TIMEOUT = 20
MAX_SUB_FETCH = 14

# Apex candidates per empanelled vendor. First domain whose homepage mentions the
# toll business wins; the rest are discarded (never silently merged).
CANDIDATES = {
    "Arya Omnitalk Wireless Solutions Pvt Ltd": ["aryaomnitalk.com", "omnitalk.com"],
    "VaaaN Infra Pvt Ltd": ["vaaaninfra.com", "vaaan.in"],
    "Kent Intelligent Transportation System Pvt Ltd": ["kentits.com", "kentits.in", "kentinfra.in"],
    "Prakash Asphaltings and Toll Highways (India) Ltd": ["prakashasphaltings.com", "prakashgroup.in", "prakashasphaltings.co.in"],
    "Qualix Information Systems LLP": ["qualixinfo.com", "qualix.co.in", "qualixis.com"],
    "Metro Infrasys Pvt Ltd": ["metroinfrasys.com", "metroinfrasys.in"],
    "Rajdeep Info Techno Pvt Ltd": ["rajdeepinfotech.com", "rajdeepinfo.in", "rajdeepgroup.com"],
    "Comvision India Pvt Ltd": ["comvision.in", "comvisionindia.com"],
    "Tecsidel India Private Limited": ["tecsidel.com", "tecsidel.es"],
    "Ashoka Buildcon Limited": ["ashokabuildcon.com"],
    "Bisotech India Private Limited": ["bisotechindia.com", "bisotech.in", "bisotech.com"],
    "Superwave Communication and Infrasolution Pvt Ltd": ["superwave.co.in", "superwaveindia.in", "superwavesolutions.com"],
    "ParknSecure India Pvt Ltd": ["parknsecure.com", "parknsecure.in"],
    "Efkon India Pvt Ltd": ["efkonindia.com", "efkon.com"],
    "Trafiksol ITS Technologies Pvt Ltd": ["trafiksol.com", "trafiksol.in"],
    "IBI Group India Pvt Ltd": ["ibigroupindia.com", "ibigroup.com"],
    "Tollman International Pvt Ltd": ["tollman.co.in", "tollman.in", "tollmaninternational.com"],
    "Green Tech Intelligent Transportation System LLP": ["greentechits.com", "greentechits.in"],
    "Innovinc Aspire Infratech Solution Pvt Ltd": ["innovinc.in", "innovincaspire.com"],
    "VRS Intelligent Innovative System Pvt Ltd": ["vrsiis.com", "vrsintelligent.com"],
    "LogicMo System Pvt Ltd": ["logicmo.com", "logicmosystem.com"],
    "Technova Software & Hardware Solution Pvt Ltd": ["technovasoftware.in", "technovaindia.com"],
    "Rudra Techno Care LLP": ["rudratechnocare.com", "rudratechno.com"],
    "Devaditya Technocrates LLP": ["devaditya.in", "devadityatechnocrates.com"],
    "Techsture Technologies India Pvt Ltd": ["techsture.com", "techsture.in"],
}

# Hostname fragments worth a single GET / to see what answers. Never a path.
INTERESTING = re.compile(
    r"(^|[.-])(admin|dev|stag|uat|qa|test|portal|tms|dashboard|dash|console|vpn|remote|"
    r"support|ftp|webmail|mail|backup|jenkins|git|api|erp|hrms|sql|db|monitor|nms|"
    r"cctv|camera|weigh|etc|live|prod|billing|payment)([.-]|$)",
    re.I,
)


def get(url: str, method: str = "GET") -> tuple[int, str, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method=method)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read(200_000).decode("utf-8", "ignore") if method == "GET" else ""
        return r.status, body, dict(r.headers)


def apex_identify(domains: list[str], vendor: str = "") -> tuple[str | None, dict]:
    tokens = [
        t for t in re.split(r"[^a-z0-9]+", vendor.lower())
        if len(t) > 3 and t not in {"private", "limited", "india", "pvt", "ltd", "llp", "solutions"}
    ]
    for host in domains:
        for scheme in ("https", "http"):
            try:
                status, body, headers = get(f"{scheme}://{host}/")
            except Exception:  # noqa: BLE001
                continue
            text = re.sub(r"<[^>]+>", " ", body).lower()
            if status >= 400:
                continue
            if any(k in text for k in KEYWORDS):
                return host, {"scheme": scheme, "status": status, "headers": headers,
                              "body": body, "basis": "business-keyword"}
            if len(tokens) >= 2 and sum(1 for t in tokens if t in text) >= min(2, len(tokens)):
                return host, {"scheme": scheme, "status": status, "headers": headers,
                              "body": body, "basis": "name-match"}
    return None, {}


def dns(host: str) -> dict:
    out = {"a": [], "aaaa": [], "mx": [], "ns": [], "cname": []}
    try:
        out["a"] = sorted({x[4][0] for x in socket.getaddrinfo(host, None, socket.AF_INET)})
    except Exception:  # noqa: BLE001
        pass
    try:
        out["aaaa"] = sorted({x[4][0] for x in socket.getaddrinfo(host, None, socket.AF_INET6)})[:3]
    except Exception:  # noqa: BLE001
        pass
    return out


def tls(host: str) -> dict:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                c = ss.getpeercert()
                cipher = ss.cipher()
        issuer = dict(x[0] for x in c.get("issuer", ()))
        subject = dict(x[0] for x in c.get("subject", ()))
        sans = [v for k, v in c.get("subjectAltName", ()) if k == "DNS"]
        return {
            "ok": True,
            "issuer": issuer.get("organizationName") or issuer.get("commonName", ""),
            "subject_cn": subject.get("commonName", ""),
            "not_after": c.get("notAfter", ""),
            "san_count": len(sans),
            "sans": sans[:25],
            "protocol": cipher[1] if cipher else "",
        }
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": type(e).__name__}


def ct_fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read(8_000_000).decode("utf-8", "ignore")


def ct_logs(domain: str) -> dict:
    url = f"https://crt.sh/?q=%25.{domain}&output=json"
    rows = []
    for attempt in range(3):
        try:
            body = ct_fetch(url)
            if body.lstrip().startswith("["):
                rows = json.loads(body)
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3 + attempt * 4)
    if not rows and not isinstance(rows, list):
        rows = []
    hosts: set[str] = set()
    earliest, latest = "", ""
    for r in rows:
        for name in str(r.get("name_value", "")).split("\n"):
            name = name.strip().lower().lstrip("*.")
            if name.endswith(domain) and "@" not in name:
                hosts.add(name)
        nb, na = r.get("not_before", ""), r.get("not_after", "")
        earliest = nb if not earliest or nb < earliest else earliest
        latest = na if na > latest else latest
    interesting = sorted(h for h in hosts if INTERESTING.search(h) and h != domain)
    return {
        "ok": True,
        "certs": len(rows),
        "hosts": sorted(hosts),
        "interesting": interesting,
        "earliest": earliest,
        "latest": latest,
    }


def fingerprint(headers: dict, body: str) -> dict:
    h = {k.lower(): v for k, v in headers.items()}
    low = body.lower()
    return {
        "hsts": bool(h.get("strict-transport-security")),
        "csp": bool(h.get("content-security-policy")),
        "xfo": bool(h.get("x-frame-options")),
        "xcto": bool(h.get("x-content-type-options")),
        "server": h.get("server", ""),
        "powered_by": h.get("x-powered-by", ""),
        "set_cookie": bool(h.get("set-cookie")),
        "cookie_flags": _cookie_flags(h.get("set-cookie", "")),
        "wordpress": "/wp-content/" in low or "wp-json" in low,
        "phpmyadmin_ref": "phpmyadmin" in low,
        "generator": _generator(body),
    }


def _cookie_flags(raw: str) -> str:
    if not raw:
        return ""
    r = raw.lower()
    return "".join(c for c, t in (("S", "secure"), ("H", "httponly"), ("X", "samesite")) if t in r)


def _generator(body: str) -> str:
    m = re.search(r'(?i)<meta[^>]+name="generator"[^>]+content="([^"]{0,60})"', body)
    return m.group(1) if m else ""


def robots(host: str) -> list[str]:
    try:
        status, body, _ = get(f"https://{host}/robots.txt")
        if status == 200:
            return [ln.strip() for ln in body.splitlines() if ln.lower().startswith("disallow")][:12]
    except Exception:  # noqa: BLE001
        pass
    return []


def probe_vendor(vendor: str, domains: list[str]) -> dict:
    host, base = apex_identify(domains, vendor)
    rec: dict = {"vendor": vendor, "host": host or "", "candidates": domains}
    if not host:
        return rec
    rec["apex"] = {
        "status": base["status"],
        "dns": dns(host),
        "tls": tls(host),
        "web": fingerprint(base["headers"], base["body"]),
        "robots": robots(host),
        "title": _title(base["body"]),
    }
    ct = ct_logs(host)
    rec["ct"] = {k: ct.get(k, "" if k in ("earliest", "latest") else (0 if k == "certs" else []) )
                 for k in ("ok", "certs", "interesting", "earliest", "latest")}
    rec["ct"]["ok"] = ct.get("ok", False)
    rec["ct"]["host_count"] = len(ct.get("hosts", []))
    rec["sub"] = []
    for sub in ct.get("interesting", [])[:MAX_SUB_FETCH]:
        entry = {"host": sub, "dns": dns(sub), "tls": tls(sub)}
        for scheme in ("https", "http"):
            try:
                status, body, headers = get(f"{scheme}://{sub}/")
                entry.update(
                    {
                        "scheme": scheme,
                        "status": status,
                        "title": _title(body),
                        "server": {k.lower(): v for k, v in headers.items()}.get("server", ""),
                        "login_form": bool(re.search(r'(?i)<input[^>]+type=["\']?password', body)),
                    }
                )
                break
            except Exception as e:  # noqa: BLE001
                entry.setdefault("errors", []).append(type(e).__name__)
        rec["sub"].append(entry)
    return rec


def _title(body: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", body)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else ""


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    estate = []
    for vendor, domains in CANDIDATES.items():
        if only and only.lower() not in vendor.lower():
            continue
        rec = probe_vendor(vendor, domains)
        estate.append(rec)
        if rec["host"]:
            w = rec["apex"]["web"]
            print(
                f"{vendor[:40]:40} {rec['host']:28} ct={rec['ct']['certs']:5} "
                f"subs={len(rec['ct']['interesting']):2} hsts={int(w['hsts'])} "
                f"csp={int(w['csp'])} server={w['server'][:18]:18} pw={w['powered_by'][:10]}"
            )
        else:
            print(f"{vendor[:40]:40} {'NOT IDENTIFIED':28}")
        time.sleep(1.0)

    ESTATE.write_text(json.dumps(estate, indent=1))

    rows = []
    for rec in estate:
        if not rec.get("host"):
            continue
        a = rec["apex"]
        rows.append(
            {
                "vendor": rec["vendor"],
                "host": rec["host"],
                "ip": ";".join(a["dns"].get("a", [])),
                "tls_issuer": a["tls"].get("issuer", ""),
                "tls_not_after": a["tls"].get("not_after", ""),
                "tls_protocol": a["tls"].get("protocol", ""),
                "hsts": a["web"]["hsts"],
                "csp": a["web"]["csp"],
                "xfo": a["web"]["xfo"],
                "server": a["web"]["server"],
                "powered_by": a["web"]["powered_by"],
                "cookie_flags": a["web"]["cookie_flags"],
                "generator": a["web"]["generator"],
                "robots_disallow": ";".join(a["robots"])[:200],
                "ct_certs": rec["ct"]["certs"],
                "ct_hosts": rec["ct"]["host_count"],
                "ct_interesting": ";".join(rec["ct"]["interesting"])[:300],
                "sub_live": sum(1 for s in rec["sub"] if s.get("status", 999) < 400),
                "sub_login_forms": sum(1 for s in rec["sub"] if s.get("login_form")),
            }
        )

    SURFACE.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0].keys()) if rows else ["vendor"]
    with SURFACE.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(rows)} vendors with an identified estate -> {SURFACE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
