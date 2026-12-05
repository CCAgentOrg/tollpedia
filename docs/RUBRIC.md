# Per-plaza information-quality rubric

Every plaza carries a 0–100 score and an A–E grade. The score describes **how much we can prove about this plaza**, not how important it is. A busy plaza with a bad record still scores badly.

Computed by `collectors/build_quality.py` into `plaza_quality_graded`, mirrored into `web/plazas.json` (`q: [score, grade]`, `qm: missing[]`, `qp: [identity, money, traffic, place, admin]`) and served at `/api/tollpedia/quality`. Run `python3 collectors/verify.py` after any change — it asserts the grade distribution and that every plaza has a score.

## Weights

| Block | Pts | What earns them |
|---|---|---|
| Identity | 25 | NHAI master match (10 exact / 8 fuzzy / 0 synthetic) · plaza code (5) · PIU + RO named (5) · rate notification referenced (5) |
| Money | 25 | Car single + monthly notified (15) · all four vehicle classes present (5) · effective date ≤ 14 months old (5) |
| Traffic | 20 | Months reported, scaled 15 × months/22 (15) · recent month present (5) |
| Place | 15 | Coordinates (5) · lane count (3) · nearby POI in ≥3 groups (4) · police contact, NHAI field or mapped station (3) |
| Admin | 15 | Concessionaire named (5) · project + concession type (4) · phone (3) · facilities text: hospital, rest area, weighbridge (3) |

Grades: **A ≥ 85**, **B 70–84**, **C 55–69**, **D 40–54**, **E < 40**.

## Reading the grade

- **A** — can be quoted: matched to NHAI, rates notified and dated, traffic history, facilities known.
- **B** — trustworthy on money, thin on place or history.
- **C** — usable for orientation; check rates at the plaza.
- **D** — we know the name and little else. Common for IHMCL-only names we could not resolve to an NHAI record.
- **E** — a row in a government report, nothing more. Do not publish a rate or a revenue figure from an E record.

## Honesty rules

- Missing data costs points; it is never imputed. A field we did not fetch scores zero, it does not score "assumed".
- Traffic months come from IHMCL monthly reports only. A plaza that reports to a state authority and not to IHMCL scores low on Traffic — that is a statement about IHMCL coverage, not about the plaza.
- The grade does not measure service quality (queue times, staff, road condition) — we have no public feed for that.
- Recompute after every parse or crosswalk change; a stale grade is worse than none.
