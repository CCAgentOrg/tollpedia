# Dataset versions

One row per content-addressed build (D23, `docs/ENGINEERING.md`). Manifests are immutable;
`web/version.json` points at the current one. A version is a sha256 over every table digest,
every committed CSV and every served JSON payload, so two builds of the same inputs match.

| version | artifacts | tables | web files | previous |
| --- | --- | --- | --- | --- |
| `0e283bf51af8a086` | 2666 | 12 | 2645 | be9981ba7e6fa4b3 |
| `be9981ba7e6fa4b3` | 2664 | 12 | 2645 | — |
