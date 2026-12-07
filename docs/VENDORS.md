# Plaza software vendors — register and hygiene baseline

Status 2026-12-05. Two questions live here, and they have very different evidence:

1. **Who may supply plaza software?** Answerable exactly. IHMCL publishes an empanelled
   system-integrator (SI) list; only empanelled SIs may bid for ETC scope (RFE §1.4).
2. **Is a given vendor's software hygienic?** Only partially answerable from outside. What
   the program *demands* is contractual and quotable. What the vendor *actually runs* at a
   plaza is not published per plaza, and no external scan substitutes for it.

Sources: `data/raw/vendors/ihmcl-empanelled-sis-2024-04.pdf` (IHMCL/Empanelment/RFE/2024, 26.04.2024),
`data/raw/vendors/ihmcl-rfe-2021.pdf` (RFE, 28.10.2021, 169 pp). Both hashed in `data/sources.csv`.
Register CSV: `data/clean/vendor_empanelment.csv`. Web posture: `data/clean/vendor_web_posture.csv`.

## 1. The empanelled list (25 entries, 21.04 / 26.04.2024)

| # | Vendor | Empanelled |
|---|---|---|
| 1 | Arya Omnitalk Wireless Solutions Pvt Ltd | 20 Dec 2021 |
| 2 | VaaaN Infra Pvt Ltd | 20 Dec 2021 |
| 3 | Kent Intelligent Transportation System Pvt Ltd | 20 Dec 2021 |
| 4 | Prakash Asphaltings and Toll Highways (India) Ltd | 29 Dec 2021 |
| 5 | Qualix Information Systems LLP | 29 Dec 2021 |
| 6 | Metro Infrasys Pvt Ltd | 03 Jan 2022 |
| 7 | Rajdeep Info Techno Pvt Ltd | 03 Jan 2022 |
| 8 | Comvision India Pvt Ltd | 03 Jan 2022 |
| 9 | Tecsidel India Pvt Ltd + Intelliroute India Services LLP (consortium) | 05 Jan 2022 |
| 10 | Ashoka Buildcon Ltd | 05 Jan 2022 |
| 11 | Green Tech ITS LLP + Comnet Vision India (consortium) | 05 Jan 2022 |
| 12 | Bisotech India Pvt Ltd | 13 Jan 2022 |
| 13 | Superwave Communication and Infrasolution Pvt Ltd | 21 Jan 2022 |
| 14 | ParknSecure India Pvt Ltd | 11 Feb 2022 |
| 15 | Efkon India Pvt Ltd | 17 Feb 2022 |
| 16 | LogicMo System Pvt Ltd + Suroj Buildcon Pvt Ltd (consortium) | 18 Feb 2022 |
| 17 | Trafiksol ITS Technologies Pvt Ltd | 28 Mar 2022 |
| 18 | Technova Software & Hardware Solution Pvt Ltd + Jai Buildcon Pvt Ltd (consortium) | 17 Mar 2022 |
| 19 | Devaditya Technocrates LLP | 18 Apr 2022 |
| 20 | IBI Group India Pvt Ltd | 06 Jun 2022 |
| 21 | Rudra Techno Care LLP + Ashirwad Smart Infralink Pvt Ltd (consortium) | 07 Jul 2022 |
| 22 | VRS Intelligent Innovative System Pvt Ltd + Speedway Industries Pvt Ltd (consortium) | 17 May 2023 |
| 23 | Innovinc Aspire Infratech Solution Pvt Ltd + RK Chavan Infrastructure Pvt Ltd (consortium) | 17 May 2023 |
| 24 | Tollman International Pvt Ltd + Worldfa Exports Pvt Ltd (consortium) | 21 Jun 2023 |
| 25 | Techsture Technologies India Pvt Ltd + Royal Infraengineering Pvt Ltd (consortium) | 22 Dec 2023 |

Nothing in this document says any of them runs a specific plaza. That mapping is the witness of
the LOA and the plaza's "technical user manual" — the RFE treats a mismatch between the manual and
the plaza as a suspension ground. It is not published as open data (issues #30, #31).

## 2. The hygiene bar the program already sets

These are contractual, not opinion. Clause references are to the 2021 RFE (169 pp).

| Bar | Requirement | Clause |
|---|---|---|
| Process maturity | CMMi L3 or above | EC-7, p.15 |
| IT service mgmt | ISO 20000 | EC-7, p.15 |
| Information security | **ISO 27001:2013 ISMS** | EC-7, p.15 |
| Cloud controls | ISO 27017:2015 | EC-7, p.15 |
| Quality | ISO 9001:2015 | EC-7, p.15 |
| Application assurance | **Valid CERT-In-empanelled certification of the TMS (toll management system)** | EC-9, p.15 |
| Independent audit | **CERT-In and SQTC empanelled system audit, once a year**; failure is a suspension ground | Suspension cl. (e)/(g) |
| Protocol conformance | ICD 2.5 or latest; >10 days off-spec is a suspension ground (min. 3 months) | Suspension cl. (h) |
| Anti-fraud | No manual postings outside the Manual Transaction Policy; no wrong IP↔TMCC mapping; >2% manual transactions in a month is a trigger | Suspension cl. (a)–(c) |
| Privacy | DPDP Act 2023 non-compliance is a suspension ground | Suspension cl. (i) |
| Debarment | No blacklisting by IHMCL/NHAI or any government | EC-8, p.15 |

Platform-level hygiene the RFE also mandates, verbatim in the technical annexures: licensed
antivirus and OS on plaza systems, hardware firewall per plaza, SSL/VPN remote access only,
encrypted or token-based data in transit ("All data should be encrypted or token-based" — web
API/MQTT clause), encrypted local storage for AVC dumps, and role-assigned usernames.

Consumer reading: the bar is high on paper and the enforcement lever exists (annual CERT-In audit,
suspension). What is never published is *which* plaza passed *which* audit — the register of
certificates stays with IHMCL.

## 3. What we can actually observe (2026-12-05)

`collectors/vendor_probe.py` makes one HTTPS GET of `/` plus `/.well-known/security.txt` per vendor
domain and reads the handshake. That is A0/A1 passive: no auth, no payloads, no enumeration.
**It is evidence about the vendor's corporate website, not about plaza software** — treat the two
as separate claims, always.

| Vendor | Domain confirmed | TLS | HSTS | CSP | security.txt |
|---|---|---|---|---|---|
| Arya Omnitalk | aryaomnitalk.com | valid (LE) | ✗ | ✓ | ✗ |
| VaaaN Infra | vaaaninfra.com | valid (LE) | ✗ | ✗ | ✗ |
| Metro Infrasys | metroinfrasys.com | valid | ✗ | | ✗ |
| Comvision India | comvision.in | valid | ✗ | | ✗ |
| Tecsidel | tecsidel.com | valid | ✓ | | ✗ |
| Efkon | efkon.com | valid | ✓ | | ✗ |
| Ashoka Buildcon | ashokabuildcon.com | valid | ✗ | | ✗ |
| ParknSecure | parknsecure.com | valid | ✗ | | ✗ |
| Innovinc Aspire | innovinc.in | valid | ✓ | | ✗ |
| Trafiksol ITS | trafiksol.in → /Auth/Login (TrafikDOC) | valid | | | ✗ |

Full row-level data (issuer, expiry, XFO, banners): `data/clean/vendor_web_posture.csv`.
Domains not confirmed are left blank in the CSV with `identified=False` — do not fill one in from
memory; a wrong domain turns into a false claim about a named company.

Two things this table does **not** prove: (a) that a vendor without `security.txt` has no security
program — most Indian SMEs don't publish one; (b) anything at all about lane or plaza software.

## 4. Next climb (gated)

- **Vendor→plaza attribution** (#30/#31): LOA/award letters and the plaza technical user manual
  under RTI, or the SI's own contract notices. One plaza confirmed by document beats 1,200 guessed.
- **Certificate evidence at scale**: ISO 27001 certificate numbers are checkable against the
  certification body's register — that turns "claims ISO 27001" into `confirmed`. This is the
  single highest-value upgrade to this file.
- **CERT-In audit trail**: whether IHMCL publishes audit completion per SI/year. It does not today;
  an RTI to IHMCL is the path. Do not allege a failed audit without the document.
- **Incident record**: only named, dated, sourced events (e.g. a plaza outage reported in writing).
  No inference from a missing `security.txt`.

## Rules

- Never describe `plaza.lanes` or a vendor's lane count as "ETC lanes".
- A vendor named here is *eligible to bid*, not *responsible for* any plaza's behaviour.
- Any hygiene claim carries its evidence class: contractual (clause), certificate (register),
  observed (this probe), or unknown. Unknown stays unknown.

## Acquirer banks — the layer between the SI and the money

The system integrator runs the lane; the **acquirer bank** settles the NETC transaction and is who
NPCI actually maps to the plaza (plaza code × Acquirer ID, per NPCI's 2021 FASTag clarification).
IHMCL on-boards each NETC lane "by an acquirer"; NETC PG §9.3 makes re-acquisition — a plaza
changing bank — an explicit process. That makes acquirer a moving field, tracked in
`plaza_acquirer` (one row per validity window) rather than a single attribute. The SI empanelment
list in this file says nothing about acquirers, and an acquirer's presence says nothing about the
SI. Acquirers run their own NETC self-service portals, and the plaza list behind one is
evidence of who that acquirer on-boards: `netcacq.airtelpayments.bank.in` `/netc-portal/online/v1/fetch-plaza-list`
returns 114 plazas (97 keyed, 17 state-road/outside register) and seeded the layer on 2026-12-06.
The response is AES-wrapped per session, so replay needs a browser capture; the sandbox is
Cloudflare-blocked, ocitwo is not. Fill the rest via documents: `docs/RTI-ACQUIRER.md` and the acquirer layer section of
`docs/COVERAGE.md`.

### Acquirer portals expose their own plaza lists

Acquiring banks run customer portals that list the plazas they serve. Airtel Payments Bank's
(`netcacq.airtelpayments.bank.in`, "online pass") returns its list at
`POST /netc-portal/online/v1/fetch-plaza-list`: 114 plazas on 2026-12-06, 97 inside the NHAI
register and 17 outside it (state-road plazas such as RSRDC's, the 570xxx series, plus test
entries `PLZ001` and `009003`). The body is an encrypted `key`/`data` pair minted in the page's
JS, so the endpoint cannot be called cold; replay needs a live browser session. Cloudflare blocks
this box and headless Chrome; a replay from ocitwo (Indian egress) with the browser's cookies
worked. `collectors/import_acquirer_portals.py` turns a saved capture plus `.meta.json` sidecar
into `plaza_acquirer` rows (method `acquirer_portal`, tier T2) and lists unmatched codes in
`data/clean/acquirer_portal_unmatched.csv`. A portal list covers only that acquirer's plazas and
is a lead, not a census. Every other `netcacq.<bank>.bank.in` name tested (13 banks) does not
resolve — the host pattern is Airtel's product naming, not an industry convention.

## 6. Where an attack would plausibly start (2026-12-07)

A1 sweep of all 25 empanelled SIs' corporate estates — DNS, TLS handshake, homepage headers,
certificate transparency — is scored in `data/clean/vendor_cyber.csv` and interpreted in
`CyberOpsec/reviews/2026-12-07-plaza-si-estate-review.md`. Ranked candidates for "who was running
the toll-plaza server whose configs were listed": Trafiksol ITS, Tollman International, Techsture
Technologies, Qualix Information Systems (least-maintained own estate), then Ashoka Buildcon and
VaaaN Infra on mail/appliance hygiene. Ranking is a prior, not a finding: it is built from
marketing-site headers, WordPress/PHP versions and sub-host certificates, and it says nothing about
what runs at a barrier. Confirm nothing until the award/LOA gives a plaza→SI mapping (#30, #31).
