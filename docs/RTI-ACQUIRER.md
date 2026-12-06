# RTI — plaza-wise acquirer bank mapping (Tollpedia)

Purpose: obtain the only document that can populate `plaza_acquirer` at scale. The mapping is held
by IHMCL (on-boarding) and NPCI (plaza code × Acquirer ID). NPCI is a company, not a public
authority; NHAI and IHMCL are reachable under the RTI Act, IHMCL through NHAI's CPIO.

Status: **draft — not filed.** File after a human reads it; record filing date and reply in
`data/sources.csv` when it lands.

---

**To:** The Central Public Information Officer, National Highways Authority of India (NHAI),
G-5 & 6, Sector 10, Dwarka, New Delhi 110075 — with a copy to the CPIO, Indian Highways Management
Company Ltd (IHMCL), New Delhi.

**Subject:** Information under Section 6(1) of the Right to Information Act, 2005 — plaza-wise
acquirer bank mapping for NETC/FASTag fee plazas, and re-acquisition records.

**Fee:** ₹10 by IPO/DD/banker's cheque payable to NHAI, or as the CPIO directs.

**Particulars of information sought (FY 2021-22 to date):**

1. For each fee plaza notified under the National Highways Fee (Determination of Rates and
   Collection) Rules, 2008, the name of the **acquirer bank** currently on-boarded for its NETC
   lanes, and the **Acquirer ID** NPCI has mapped to that plaza code — in a spreadsheet or CSV if
   maintained in electronic form.
2. The **date of on-boarding** of the acquirer for each plaza, and the date each NETC lane went
   live, plaza-wise.
3. Every **re-acquisition** (change of acquirer bank) since 01.04.2024: plaza name and code, old
   acquirer, new acquirer, effective date, and the approval reference under the NETC procedural
   guidelines §9.3.
4. The **format and system of record** in which this mapping is maintained by IHMCL, and the
   designated officer responsible for it.
5. The number of fee plazas currently **without a live acquirer** or with NETC lanes not yet
   on-boarded, plaza-wise if listed.

**Not sought:** any tag-holder or vehicle-level data, or any personal information. Aggregates and
plaza-level bank names only.

**Preferred format:** CSV/XLSX by email, or photocopies by post.

---

## Follow-up rules

- Reply lands → hash the file, add a `data/sources.csv` row (T1), convert to
  `data/clean/plaza_acquirer.csv` rows with `method = rti` or `netc_onboarding`, `source_id` = that row.
- Partial reply → still usable: enter only the plazas named; the coverage fraction moves honestly.
- Refusal → record the refusal in `docs/COVERAGE.md` and the first-appeal grounds; do not infer
  mappings from bank marketing pages.
- Never publish a mapping without the document: `verify.py` refuses rows without a source id.
