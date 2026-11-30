# 0003. Findings of probe PR1 (Barranquilla, 12 months, 28 Nov 2026)

First contact with real data. Maintainer: `racosta-data`.

| Finding | Evidence | Consequence |
|---|---|---|
| 87 Sentinel-2 L2A products in 12 months, all with an MD5 checksum | Probe report, `with_md5 = 87` | A2 is implementable with the published checksum |
| Every product is in one tile, T18PWT | `tiles = {T18PWT: 87}` for an approximate city box | B3 depends on that single tile footprint. PR2 still has to check the polygon against it |
| Baselines seen: 05.11 (12), 05.12 (54), 05.13 (21) | `baselines` in the report | 75 of 87 scenes (86%) would have been rejected by A3 with the old list |
| Median size 654.5 MB, total 55.1 GB | `median_size_mb`, `total_size_gb` | Fits comfortably on the maintainer's disk |
| No quota headers in the responses | `quota_headers_seen = {}` | Limits unknown. An empty list does not prove there are none |
| Download returned HTTP 401 with a client-credentials token | Probe output | Needs another access method (account login with the public client) |

## Decision: S2 amended

The supported list becomes 04.00, 05.00, 05.09, 05.10, 05.11, 05.12, 05.13.

- The offset of -1000 is documented by ESA for baselines from 04.00 on. ESA states the offset follows the processing baseline, not the date.
- 05.13 was announced by ESA for deployment on 21 September 2026, with minor metadata updates (PSD 15.2). Nothing announced there touches radiometry.
- Nothing was verified for 05.12. Cell C2 protects against this: it reads the offset from the product metadata and fails the scene if it differs from -1000. The first downloaded 05.12 and 05.13 products must be opened and their offset confirmed.

## What this shows about the design

The original list came from a forum post and was already out of date. The rule "an unseen baseline fails until added on purpose" worked as designed, and the drift alert (fail rate above 50% of evaluated scenes in a run) would have fired for A3 on this very data (86%). A new processing baseline is a routine event, so adding one is a normal reviewed change: edit `config/rules/`, run the tests, open a pull request.
