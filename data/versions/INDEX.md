# Dataset versions

One row per content-addressed build (D23, `docs/ENGINEERING.md`). Manifests are immutable;
`web/version.json` points at the current one. A version is a sha256 over every table digest,
every committed CSV and every served JSON payload, so two builds of the same inputs match.

| version | artifacts | tables | web files | previous |
| --- | --- | --- | --- | --- |
| `94c233c9ee669c0a` | 2678 | 14 | 2646 | a1c3a6fa0972da20 |
| `a1c3a6fa0972da20` | 2673 | 14 | 2646 | 047c2809b4d0c4dc |
| `047c2809b4d0c4dc` | 2673 | 14 | 2646 | cf1602e76d2e96fa |
| `cf1602e76d2e96fa` | 2673 | 14 | 2646 | 1783fbf40975a879 |
| `1783fbf40975a879` | 2673 | 14 | 2646 | 048092efb1da4a2e |
| `048092efb1da4a2e` | 2672 | 14 | 2646 | 589e574cd0acfcf9 |
| `589e574cd0acfcf9` | 2672 | 14 | 2646 | b63acb6fae427610 |
| `b63acb6fae427610` | 2672 | 14 | 2646 | abe6994343d55943 |
| `abe6994343d55943` | 2672 | 14 | 2646 | 14f371f38ad55f91 |
| `14f371f38ad55f91` | 2672 | 14 | 2646 | a343d3181fb2e951 |
| `a343d3181fb2e951` | 2671 | 14 | 2646 | bb6546003fde6a4e |
| `bb6546003fde6a4e` | 2671 | 14 | 2646 | 0569960c2b675b6a |
| `0569960c2b675b6a` | 2671 | 14 | 2646 | 96833ab952d23b62 |
| `96833ab952d23b62` | 2671 | 14 | 2646 | 5a6852ac249db85b |
| `5a6852ac249db85b` | 2670 | 14 | 2645 | 0e283bf51af8a086 |
| `0e283bf51af8a086` | 2666 | 12 | 2645 | be9981ba7e6fa4b3 |
| `be9981ba7e6fa4b3` | 2664 | 12 | 2645 | — |
