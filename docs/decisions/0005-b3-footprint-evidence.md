# 0005. B3 by footprint: evidence from 89 scenes (10 dic 2026)

Maintainer: `racosta-data`. Municipality: BARRANQUILLA (DIVIPOLA 08001), layer DANE MGN2025, municipal level, GeoJSON,
SHA-256 of the zip `5fd29402e475b7a19a80165987c5189f02d331e83eff6f1a6715459d770e921a`.

## Evidence

Catalogue search, last 12 months, metadata only (no download, no pixels), `scripts/footprint_coverage.py`:

| Item | Result |
|---|---|
| Products searched | 89 |
| Covering the whole municipality | 88 |
| Not covering it | 1: `S2A_MSIL2A_20260929T154001_N0513_R068_T18PWT_20260929T232412` |
| Tiles | T18PWT only |
| Failing scene: vertices of the municipality inside the footprint | 3.629 of 3.908 |
| Failing scene: edges crossing the footprint boundary | 2 |

The failing scene is a real partial coverage, not a boundary grazing the city. The check is geometric: it counts
vertices, not area. The area left uncovered has not been computed.

## Decision

B3 stays at **100% strict** in v1. Relaxing it would be a decision made from one scene, without evidence that the
rejected scene is useful. The scene is rejected by B3 with code DQ-512.

## What this does not decide

- Cloud cover and usable coverage (C3) depend on pixels and the SCL mask. They remain pending calibration and need
  the geospatial library, which is not approved.
- The vertex check is a first signal. A footprint can have all vertices inside and still leave an area uncovered
  only if an edge crosses, which the crossing check excludes. Touching boundaries are not counted as crossings
  (documented limit).

## Consequence

With 88 of 89 scenes covering the city in full, the strict rule rejects about 1% of the year's scenes for this
territory. That is the expected cost of a strict rule and is recorded here so it is not discovered later.
