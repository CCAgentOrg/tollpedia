# Acquirer redirect URLs (NETC merchant search → acquiring bank)

The NETC merchant search (`rajmargyatra.nhai.gov.in/nhai/api/monthlypassredirect`) maps every
merchant to an acquirer ID. Submitting `merchant=<plazaCode>~<acquirerId>` plus the captcha to
`POST /NETCMerchantPage/tollPlazaSelect.htm` returns:

```markdown
"<actionURL>~<token>"
```

The page's JS sets the form action to the first part and posts the second part as `bankData`; the
token is per-request and short-lived. Below is the action URL observed for each acquirer ID on
2026-12-06 (one plaza per ID; the captcha is a static, case-sensitive image — see docs/COVERAGE.md).

| acquirerId | plazas | action URL (redirect target) | reading |
| --- | --- | --- | --- |
| 720377 | 718 | https://etoll.idfcbank.com/AcqPassIssuance/issuenewpass | IDFC FIRST Bank |
| 720301 | 446 | https://acqweb.icici.bank.in/ONLINEPASS/OnlinePass.aspx | ICICI Bank (national) |
| 720039 | 311 | https://netcacq.airtelpayments.bank.in:443/netc-acquiring-online-pass/home | Airtel Payments Bank |
| 720022 | 280 | https://kotaknetcacq-onlinepass.comvision.io/pass/purchase | Kotak via Comvision |
| 720303 | 222 | https://fastagmhlogin.icici.bank.in/MTMSPG/Index | ICICI (Maharashtra instance) |
| 720026 | 191 | https://idbi.sprintpays.com/OnlinePass/ | IDBI via SprintPay |
| 720201 | 152 | https://etcdata.hitachi-payments.com/MonthlyPassEPay.aspx | Hitachi Payments (processor; bank unnamed) |
| 720233 | 128 | https://onlinepass.maximusinfoware.in/yes/PassIssuance.aspx | Maximus tenant (bank unnamed) |
| 720532 | 46 | https://netc-acq.airtelbank.com:9443/MTMSPG | Airtel Payments Bank (second ID) |
| 700013 | 35 | https://acquirerportal.axis.bank.in/MTMSPG | Axis Bank |
| 720036 | 29 | https://jioonlinepass.maximusinfoware.com/yes/PassIssuance.aspx | Jio Payments Bank via Maximus |
| 720037 | 19 | https://iblonlinepass.maximusinfoware.com/yes/PassIssuance.aspx | Indian Bank via Maximus |
| 700002 | 9 | https://fastag.hdfcbank.com:8083/NPCILocalPassIssuance/Index | HDFC Bank |
| 720030 | 3 | https://myfastagnation.co/OnlinePass/ | host dead (NXDOMAIN 2026-12-06); bank unnamed |
| 720041 | 1 | https://apbletc.viaplus.com/ACQOnlinePass/OnlinePass.aspx | ViaPlus (processor; bank unnamed) |

Notes

- The URL proves where the *redirect* goes (an acquirer or its processor tenant), not by itself
  which legal bank owns the acquiring licence where the host is a tenant (`comvision.io`,
  `maximusinfoware.*`, `sprintpays.com`, `viaplus.com`, `hitachi-payments.com`).
- `netcacq.airtelpayments.bank.in` carries `:443` and `netc-acq.airtelbank.com` carries `:9443`;
  both were observed as printed. Do not "clean" them — they are what the redirect returns.
- Re-capture after any merchant-search refresh; the acquirerId→URL mapping can move.

## A0–A2 posture of the 15 targets (2026-12-06)

A0 passive (DNS, TLS handshake, certificate) + A1 knock (`GET /`, `OPTIONS /`, `file robots.txt`,
`/.well-known/security.txt`) + one-hop A2 read of the landing pages. Run from the ocitwo Mumbai
vantage, 0.6 s pause between requests, no POST, no login, no payloads. Raw responses and the
per-host observation CSV: `data/raw/vendors/portal-a2-2026-12-06/`,
`file data/clean/acquirer_portal_posture.csv`. Nothing here is A3: no portal was authenticated to.

| acquirerId | host | DNS | TLS | cert issuer | root | robots | sec.txt | landing fingerprint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 720377 | etoll.idfcbank.com | ok | ok | Sectigo (CN `etoll.idfcfirst.bank.in`) | 403 Akamai | 403 | absent | "Access Denied" |
| 720301 | acqweb.icici.bank.in | ok | TLS 1.2 | Sectigo (CN acqweb) | 403 | 404 | absent | Akamai "Access Denied" |
| 720039 | netcacq.airtelpayments.bank.in | ok (Cloudflare) | ok | DigiCert | 200 | 403 | absent | Cloudflare "Page Not Found" on `/` |
| 720022 | kotaknetcacq-onlinepass.comvision.io | ok | ok | ZeroSSL `*.comvision.io` | 200 | 404 | absent | "NETC FASTag Acquirer Portal | Comvision" |
| 720303 | fastagmhlogin.icici.bank.in | ok | TLS 1.2 | Sectigo (CN fastagmhlogin) | 302→`/BDash` | 404 | absent | JS redirect, no `Location` header |
| 720026 | idbi.sprintpays.com | ok | TLS 1.3 | Sectigo (CN idbi.sprintpays.com) | 200 | 404 | absent | "Merchant Test Page", form action `tollFileUpload` (GET → Tomcat 400) |
| 720201 | etcdata.hitachi-payments.com | ok | TLS 1.3 | DigiCert `*.hitachi-payments.com` | 200 | 404 | absent | "Hitachi Payment Services", ASP.NET WebForms (`__doPostBack`) |
| 720233 | onlinepass.maximusinfoware.in | ok | ok | GlobalSign `*.maximusinfoware.com` | 403 | 404 | absent | IIS "403 - Forbidden" |
| 720532 | netc-acq.airtelbank.com | **NODATA** | — | — | — | — | — | label does not exist in airtelbank.com zone |
| 700013 | acquirerportal.axis.bank.in | ok | TLS 1.3 | DigiCert | 200 | 200 | absent | "Home Page - MTMS Application", `© Micromentis MTMS ver 2.4`, `/Account/Login`, OTP modal |
| 720036 | jioonlinepass.maximusinfoware.com | ok | TLS 1.2 only | GlobalSign | 403 | 404 | absent | IIS 403, same box as ibl (203.200.152.76) |
| 720037 | iblonlinepass.maximusinfoware.com | ok | TLS 1.2 only | GlobalSign | 403 | 404 | absent | IIS 403, same box |
| 700002 | fastag.hdfcbank.com | **NODATA** | — | — | — | — | — | label absent from Cloudflare-managed hdfcbank.com |
| 720030 | myfastagnation.co | **NXDOMAIN** | — | — | — | — | — | domain does not resolve |
| 720041 | apbletc.viaplus.com | ok | ok | Sectigo (SANs `apblapi`, `apblnetc`) | 200 | 404 | absent | page titled "Airtel Payments Bank - ACQUIRER", `© ViaPlus`; links `/CONSWEB`, `/TBOSInternal` (both 302, no Location) |

Reading:

- **Four of fifteen redirect targets do not resolve.** `myfastagnation.co` is NXDOMAIN;
  `netc-acq.airtelbank.com` is NXDOMAIN; `fastag.hdfcbank.com` and `apblpass.viaplus.com` are
  NODATA. Affected merchant entries: 3 (720030), 46 (720532), 9 (700002) — 58 listed plazas whose
  redirect lands on a host that does not answer DNS. Only 1 of the 58 is in our register, so the
  practical breakage today is small; the mapping is what carries it forward.
- **No host publishes** `/.well-known/security.txt` — 12 live hosts, zero. The only contact route
  published anywhere is Axis's `/Home/Contact` page. A researcher or a plaza operator who finds a
  fault has no stated channel on any of them.
- **No host sends HSTS, CSP,** `X-Frame-Options`**,** `X-Content-Type-Options` **or** `Referrer-Policy`**.**
  15/15 absent on every header, all three responses per host.
- **The processor is printed on the page more often than the bank.** Kotak's portal is Comvision's
  tenant UI on a wildcard `*.comvision.io` certificate; viaplus's page is branded for Airtel, not
  for ViaPlus's client; two Maximus tenants sit on one IIS box; Hitachi serves from its own domain
  with no bank named. Only Axis names its own stack (`Micromentis MTMS ver 2.4`).
- **IDBI serves a page titled "Merchant Test Page"** at the acquirer redirect target, and its form
  posts a file upload (`tollFileUpload`) to a Tomcat that rejects GET with 400.
- Two ICICI hosts and IDFC sit behind Akamai and return 403 to a plain GET; their landing pages are
  not observable without a browser-executed challenge. TLS 1.2 on the Maximus box (three labels) and on both ICICI hosts is the
  sub-TLS-1.3 remainder; everything else negotiates 1.3.

Limits: everything above is about the *portal front*, not the pass-issuance business logic. A 403
does not mean unreachable, and a 200 does not mean the flow works. That needs A3, one turn at a
time, with a test plaza.