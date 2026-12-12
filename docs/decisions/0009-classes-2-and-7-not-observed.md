# 0009. SCL classes 2 (dark area) and 7 (unclassified) are not observed (11 dic 2026)

Maintainer: `racosta-data`. Status: proposed, pending maintainer approval.

## Evidence

Phase 1 over the 88 covering scenes of Barranquilla (SCL histogram inside the municipality, `data/phase1/facts.json`):

| Class | Meaning | Median per scene | Maximum | Scenes above 5% |
|---|---|---|---|---|
| 2 | dark area | 0.02% | 0.37% | 0 |
| 7 | unclassified | 0.29% | 8.02% | 3 |

The detector does mark clouds and shadows (classes 3, 8, 9, 10 appear in dozens of scenes), so the observed classes are
not contaminated by them.

## Decision

Classes 2 and 7 are not observed in the usable coverage rule (C3). Observed classes: 4 vegetation, 5 bare soil,
6 water, 11 snow or ice.

## Reason

The criterion is conservative. An undecided or dark pixel must not be shown as observed. The cost is small: the classes
weigh little in the city.

## Effect

One scene changes zone: `S2B_MSIL2A_20260902T153619_N0512_R068_T18PWT`, usable coverage from 50.94% to 48.63%,
validated to rejected at the 50% threshold. No other scene changes.

## Review

Reconsider after a full year of scenes, or if a real surface turns out to be dark area in a city where it matters.
