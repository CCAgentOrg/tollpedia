#!/usr/bin/env python3
"""A1 passive probe of empanelled toll-system-integrator corporate websites.

What this measures: the vendor's *corporate web posture* — HTTPS on the apex,
certificate issuer/validity, HTTP security headers, /.well-known/security.txt,
and whether a security contact is published. It does NOT measure the plaza
application, and must never be reported as if it did.

GET/HEAD only, no auth, no payloads. A candidate domain is accepted only if its
homepage text mentions toll/ETC/FASTag/highway — otherwise it is not the
vendor and is discarded.
"""
import csv
import json
import pathlib
import re
import socket
import ssl
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "clean" / "vendor_web_posture.csv"
RAWJSON = ROOT / "data" / "clean" / "vendor_web_posture.json"

UA = "Mozilla/5.0 (compatible; tollpedia-vendor-posture/0.1; +https://cyber.cashlessconsumer.in)"
KEYWORDS = ("toll", "etc ", "fastag", "highway", "weigh", "tag reader", "plaza")
TIMEOUT = 20

# Candidate apex domains per empanelled vendor. Only the first that resolves AND
# whose homepage mentions the toll business is kept.
CANDIDATES = {
    "Arya Omnitalk Wireless Solutions Pvt Ltd": ["aryaomnitalk.com", "omnitalk.com"],
    "VaaaN Infra Pvt Ltd": ["vaaaninfra.com", "vaaan.in"],
    "Kent Intelligent Transportation System Pvt Ltd": ["kentits.com", "kentinfra.com"],
    "Prakash Asphaltings and Toll Highways (India) Ltd": ["prakashgroup.in", "prakashasphaltings.com"],
    "Qualix Information Systems LLP": ["qualixinfo.com", "qualix.in"],
    "Metro Infrasys Pvt Ltd": ["metroinfrasys.com", "metroinfrasys.in"],
    "Rajdeep Info Techno Pvt Ltd": ["rajdeepinfotech.com", "rajdeepinfo.com"],
    "Comvision India Pvt Ltd": ["comvision.in", "comvisionindia.com"],
    "Tecsidel India Private Limited": ["tecsidel.com", "tecsidel.es"],
    "Ashoka Buildcon Limited": ["ashokabuildcon.com"],
    "Bisotech India Private Limited": ["bisotechindia.com", "bisotech.in"],
    "Superwave Communication and Infrasolution Pvt Ltd": ["superwave.co.in", "superwaveindia.com"],
    "ParknSecure India Pvt Ltd": ["parknsecure.com", "parknsecure.in"],
    "Efkon India Pvt Ltd": ["efkonindia.com", "efkon.com"],
    "Trafiksol ITS Technologies Pvt Ltd": ["trafiksol.com", "trafiksol.in"],
    "IBI Group India Pvt Ltd": ["ibigroup.com"],
    "Tollman International Pvt Ltd": ["tollman.in", "tollmaninternational.com"],
    "Green Tech Intelligent Transportation System LLP": ["greentechits.com", "greentechits.in"],
    "Innovinc Aspire Infratech Solution Pvt Ltd": ["innovinc.in", "innovincaspire.com"],
    "VRS Intelligent Innovative System Pvt Ltd": ["vrsiis.com", "vrsintelligent.com"],
    "LogicMo System Pvt Ltd": ["logicmo.com", "logicmosystem.com"],
}


def fetch(url: str) -> tuple[int, str, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read(400_000).decode("utf-8", "ignore")
        return r.status, body, dict(r.headers)


def cert_info(host: str) -> dict:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                c = ss.getpeercert()
        issuer = dict(x[0] for x in c["issuer"])
        return {
            "tls": True,
            "issuer": issuer.get("organizationName") or issuer.get("commonName"),
            "not_after": c.get("notAfter"),
            "san_dns": len([v for k, v in c.get("subjectAltName", ()) if k == "DNS"]),
        }
    except Exception as e:  # noqa: BLE001 - report, never raise
        return {"tls": False, "error": type(e).__name__}


def security_txt(host: str) -> dict:
    for path in ("/.well-known/security.txt", "/security.txt"):
        try:
            status, body, _ = fetch(f"https://{host}{path}")
            if status == 200 and "Contact:" in body:
                contacts = re.findall(r"(?im)^contact:\s*(\S+)", body)
                return {"security_txt": path, "contacts": contacts[:3]}
        except Exception:  # noqa: BLE001
            continue
    return {"security_txt": None, "contacts": []}


def main() -> int:
    rows = []
    for vendor, domains in CANDIDATES.items():
        picked = None
        for host in domains:
            try:
                status, body, headers = fetch(f"https://{host}/")
            except Exception:  # noqa: BLE001
                continue
            text = re.sub(r"<[^>]+>", " ", body).lower()
            if status < 400 and any(k in text for k in KEYWORDS):
                picked = (host, headers, body)
                break
        if not picked:
            rows.append({"vendor": vendor, "host": "", "identified": False})
            continue
        host, headers, _ = picked
        ci = cert_info(host)
        sec = security_txt(host)
        hdr = {k.lower(): v for k, v in headers.items()}
        rows.append(
            {
                "vendor": vendor,
                "host": host,
                "identified": True,
                "tls": ci.get("tls"),
                "issuer": ci.get("issuer", ""),
                "not_after": ci.get("not_after", ""),
                "hsts": bool(hdr.get("strict-transport-security")),
                "csp": bool(hdr.get("content-security-policy")),
                "xfo": bool(hdr.get("x-frame-options")),
                "server_banner": hdr.get("server", ""),
                "powered_by": hdr.get("x-powered-by", ""),
                "security_txt": sec["security_txt"] or "",
                "security_contact": ";".join(sec["contacts"]),
            }
        )
        print(f"{vendor[:38]:38} {host:32} tls={ci.get('tls')} hsts={bool(hdr.get('strict-transport-security'))} sec.txt={bool(sec['security_txt'])}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "vendor", "host", "identified", "tls", "issuer", "not_after",
        "hsts", "csp", "xfo", "server_banner", "powered_by",
        "security_txt", "security_contact",
    ]
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    RAWJSON.write_text(json.dumps(rows, indent=1))
    print(f"\n{sum(1 for r in rows if r.get('identified'))} of {len(rows)} vendors identified -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
