#!/usr/bin/env python3
"""A0-A2 observation of the acquirer NETC pass-issuance portals.

A0  DNS (A/AAAA), TLS handshake per port, certificate set served.
A1  GET /, robots.txt, /.well-known/security.txt, one OPTIONS.
A2  the home page read through the window: title, form/action/input names,
    JS bundles, endpoints quoted in markup, framework and processor strings,
    security headers, contact e-mail/phone, error text.

GET/HEAD/OPTIONS only; no auth, no payload, no enumeration beyond the fixed
path set; <= 2 req/s per host. Raw bytes are kept per host under
data/raw/vendors/portal-a2-<date>/ and hashed by hash_sources.py (vendors/).
"""
import csv
import json
import pathlib
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATE = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y-%m-%d")
RAWDIR = ROOT / "data" / "raw" / "vendors" / f"portal-a2-{DATE}"
OUT = ROOT / "data" / "clean" / "acquirer_portal_posture.csv"
UA = ("Mozilla/5.0 (compatible; tollpedia-portal-posture/0.1; "
      "+https://cyber.cashlessconsumer.in)")
TIMEOUT = 20
PAUSE = 0.6

# host:port -> acquirer (the redirect target captured in the merchant search)
TARGETS = {
    "700002": ("HDFC Bank", "fastag.hdfcbank.com", 8083),
    "700013": ("Axis Bank", "acquirerportal.axis.bank.in", 443),
    "720022": ("Kotak Mahindra Bank", "kotaknetcacq-onlinepass.comvision.io", 443),
    "720026": ("IDBI Bank", "idbi.sprintpays.com", 443),
    "720030": ("Unidentified acquirer (myfastagnation.co)", "myfastagnation.co", 443),
    "720036": ("Jio Payments Bank", "jioonlinepass.maximusinfoware.com", 443),
    "720037": ("Indian Bank", "iblonlinepass.maximusinfoware.com", 443),
    "720039": ("Airtel Payments Bank (acquiring)", "netcacq.airtelpayments.bank.in", 443),
    "720041": ("ViaPlus (acquirer processor)", "apbletc.viaplus.com", 443),
    "720201": ("Hitachi Payments (acquirer processor)", "etcdata.hitachi-payments.com", 443),
    "720233": ("Unidentified acquirer (onlinepass.maximusinfoware.in)", "onlinepass.maximusinfoware.in", 443),
    "720301": ("ICICI Bank (acqweb)", "acqweb.icici.bank.in", 443),
    "720303": ("ICICI Bank (fastagmhlogin)", "fastagmhlogin.icici.bank.in", 443),
    "720377": ("IDFC FIRST Bank", "etoll.idfcbank.com", 443),
    "720532": ("Airtel Payments Bank (netc-acq)", "netc-acq.airtelbank.com", 9443),
}

FRAMEWORK_SIGNS = (
    ("ViewState", "__VIEWSTATE"), ("ASP.NET", "aspnet"),
    ("JSF", "javax.faces"), ("Struts", "struts"),
    ("Laravel", "laravel"), ("Django", "csrfmiddlewaretoken"),
    ("Spring", "whitelabel"), ("Angular", "ng-version"),
    ("React", "react"), ("jQuery", "jquery"),
    ("Bootstrap", "bootstrap"), ("Cloudflare", "cloudflare"),
    ("reCAPTCHA", "recaptcha"), ("hCaptcha", "hcaptcha"),
)
PROCESSOR_SIGNS = ("maximus", "viaplus", "comvision", "convision", "reyntec",
                   "hitachi", "euronet", "nucleus", "qtaste", "vsoft")


def raw_path(host: str, name: str) -> pathlib.Path:
    d = RAWDIR / host.replace(":", "_")
    d.mkdir(parents=True, exist_ok=True)
    return d / name


def dns(host: str) -> dict:
    out = {"a": [], "aaaa": []}
    name = host.split(":")[0]
    try:
        for fam, _, _, _, sa in socket.getaddrinfo(name, None):
            ip = sa[0]
            key = "aaaa" if ":" in ip else "a"
            if ip not in out[key]:
                out[key].append(ip)
    except Exception as e:  # noqa: BLE001
        out["error"] = type(e).__name__
    out["cnames"] = []
    try:
        import subprocess
        r = subprocess.run(["getent", "hosts", name], capture_output=True,
                           text=True, timeout=10)
        for line in r.stdout.splitlines():
            parts = line.split()
            out["cnames"] += [p for p in parts[1:] if p != name]
    except Exception:  # noqa: BLE001
        pass
    return out


def tls(host: str, port: int) -> dict:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                cert = ss.getpeercert()
                proto = ss.version()
                ciphers = ss.cipher()[0] if ss.cipher() else ""
        issuer = dict(x[0] for x in cert["issuer"])
        subj = dict(x[0] for x in cert["subject"])
        return {
            "tls": True, "version": proto, "cipher": ciphers,
            "issuer": issuer.get("organizationName") or issuer.get("commonName"),
            "subject_cn": subj.get("commonName"),
            "not_after": cert.get("notAfter"),
            "san": [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"],
        }
    except ssl.SSLCertVerificationError as e:
        return {"tls": "cert-invalid", "error": str(e)[:120]}
    except Exception as e:  # noqa: BLE001
        return {"tls": False, "error": type(e).__name__}


def req(url: str, method: str = "GET") -> dict:
    r = urllib.request.Request(url, headers={"User-Agent": UA}, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=TIMEOUT) as resp:
            body = resp.read(400_000)
            return {"status": resp.status, "headers": dict(resp.headers),
                    "body": body, "ms": int((time.time() - t0) * 1000)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "headers": dict(e.headers or {}),
                "body": e.read(200_000) if hasattr(e, "read") else b"",
                "ms": int((time.time() - t0) * 1000)}
    except Exception as e:  # noqa: BLE001
        return {"status": 0, "headers": {}, "body": b"",
                "error": type(e).__name__, "ms": int((time.time() - t0) * 1000)}


def scan(spec: str, acquirer: str) -> list[dict]:
    host, port_s = spec.rsplit(":", 1)
    port = int(port_s)
    scheme = "https" if port in (443, 9443) else "http"
    base = f"{scheme}://{host}" + ("" if port == 443 else f":{port}")
    rows = []

    def note(rung, key, value, path=""):
        rows.append({"acquirer": acquirer, "host": host, "port": port, "rung": rung,
                     "key": key, "value": str(value)[:400], "path": path})

    for k, v in dns(host).items():
        note("A0", f"dns_{k}", json.dumps(v) if isinstance(v, list) else v)
    info = tls(host, port)
    for k, v in info.items():
        note("A0", f"tls_{k}", json.dumps(v) if isinstance(v, list) else v)

    time.sleep(PAUSE)
    r = req(base + "/")
    body = r["body"][:400_000]
    raw_path(host, "root.html").write_bytes(body)
    note("A1", "root_status", r["status"])
    for h in ("server", "content-type", "location"):
        if r["headers"].get(h):
            note("A1", f"hdr_{h}", r["headers"][h], "/")
    for h in ("strict-transport-security", "content-security-policy",
              "x-frame-options", "x-content-type-options", "referrer-policy",
              "set-cookie"):
        val = r["headers"].get(h)
        note("A1", f"hdr_{h}", "present" if val else "absent", "/")
        if h == "set-cookie" and val:
            note("A1", "cookie_flags", ("Secure" in val and "HttpOnly" in val))

    for path in ("/robots.txt", "/.well-known/security.txt"):
        time.sleep(PAUSE)
        rr = req(base + path)
        note("A1", "path_status", rr["status"], path)
        if rr["status"] == 200 and rr["body"]:
            raw_path(host, path.strip("/").replace("/", "_"))
            raw_path(host, path.strip("/").replace("/", "_")).write_bytes(rr["body"][:20_000])
    time.sleep(PAUSE)
    op = req(base + "/", "OPTIONS")
    note("A1", "options_status", op["status"])
    note("A1", "options_allow", op["headers"].get("allow") or op["headers"].get("access-control-allow-methods") or "-")

    text = body.decode("utf-8", "ignore")
    note("A2", "bytes", len(body))
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if m:
        note("A2", "title", re.sub(r"\s+", " ", m.group(1)).strip()[:200])
    m = re.search(r'meta[^>]+http-equiv=["\']refresh["\'][^>]+content=["\']([^"\']+)', text, re.I)
    if m:
        note("A2", "meta_refresh", m.group(1))
    for label, pat in FRAMEWORK_SIGNS:
        if pat in text.lower():
            note("A2", "sig", label)
    low = text.lower()
    for p in PROCESSOR_SIGNS:
        if p in low:
            note("A2", "processor", p)
    for form in re.findall(r"<form[^>]*>", text, re.I)[:5]:
        note("A2", "form", re.sub(r"\s+", " ", form)[:200])
    inputs = sorted(set(re.findall(r'<(?:input|select|textarea)[^>]*name=["\']([^"\']+)', text, re.I)))
    if inputs:
        note("A2", "input_names", ",".join(inputs[:25]))
    js = sorted(set(re.findall(r'src=["\']([^"\']+\.js[^"\']*)', text, re.I)))
    note("A2", "js_count", len(js))
    for s in js[:6]:
        note("A2", "js_src", s)
    acts = sorted(set(re.findall(r'action=["\']([^"\']+)', text, re.I)))
    for a in acts[:5]:
        note("A2", "form_action", a)
    eps = sorted(set(re.findall(r'["\'](/(?:api|v1|v2|netc)[^"\'\s]{0,80})["\']', text, re.I)))[:10]
    for e in eps:
        note("A2", "endpoint", e)
    for mail in sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)))[:4]:
        note("A2", "email", mail)
    phones = sorted(set(re.findall(r"\b(?:1800[ -]?\d{3}[ -]?\d{4}|1[89]00[ -]?\d{3}[ -]?\d{3,4})\b", text)))[:3]
    for p in phones:
        note("A2", "tollfree", p)
    m = re.search(r"(?:©|&copy;|copyright)[^<]{0,80}", text, re.I)
    if m:
        note("A2", "copyright", m.group(0).strip()[:120])
    for word in ("coming soon", "under maintenance", "not found", "access denied"):
        if word in low:
            note("A2", "hint", word)
    return rows


def main() -> int:
    RAWDIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for aid, (acq, host, port) in TARGETS.items():
        spec = f"{host}:{port}"
        print(aid, spec, end=" ", flush=True)
        try:
            rows += scan(spec, acq)
            print("ok")
        except Exception as e:  # noqa: BLE001
            print("ERR", e)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["acquirer", "host", "port", "rung", "key", "value", "path"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} observations -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
