# Dataset versions

One row per content-addressed build (D23, `docs/ENGINEERING.md`). Manifests are immutable;
`web/version.json` points at the current one. A version is a sha256 over every table digest,
every committed CSV and every served JSON payload, so two builds of the same inputs match.

| version | artifacts | tables | web files | previous |
| --- | --- | --- | --- | --- |
| `a343d3181fb2e951` | 2671 | 14 | 2646 | bb6546003fde6a4e |
| `bb6546003fde6a4e` | 2671 | 14 | 2646 | 0569960c2b675b6a |
| `0569960c2b675b6a` | 2671 | 14 | 2646 | 96833ab952d23b62 |
| `96833ab952d23b62` | 2671 | 14 | 2646 | 5a6852ac249db85b |
| `5a6852ac249db85b` | 2670 | 14 | 2645 | 0e283bf51af8a086 |
| `0e283bf51af8a086` | 2666 | 12 | 2645 | be9981ba7e6fa4b3 |
| `be9981ba7e6fa4b3` | 2664 | 12 | 2645 | — |
