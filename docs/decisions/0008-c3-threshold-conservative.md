# 0008. C3 usable coverage threshold: 50% (conservative), rules version 2 (11 dic 2026)

Maintainer: `racosta-data`. Approved in conversation on 11 Dec 2026: conservative criterion, 50% minimum usable
coverage inside the municipality for a scene to be accepted (C3).

## Evidence

Calibration over 88 covering scenes of Barranquilla (12 months), `scripts/calibrate_c3.py`:

| Item | Result |
|---|---|
| Scenes read successfully | 88 of 88 (no MD5 mismatch, no error) |
| Scenes with 0% usable coverage | 15 |
| Accepted at 10% / 20% / 30% / 50% / 80% | 67 / 65 / 63 / 56 / 45 |
| Reference scene 19 Jul 2026 (0%) | Cloud medium 48.41%, cloud high 49.91%, cirrus 1.68%: the zero is real |

The valley method of the script proposed 20%. Its result depends on the 15 zeros and it is not used.

## Decision

- C3 threshold: **50%** of the municipality's pixels must be observed (contract section 4 definition).
- Rule catalog moves from version 1 to **version 2**. Version 2 changes C3 only; the other cells are unchanged.
- C3 status changes from `pending_calibration` to `active`, with error code DQ-520 (contract section 10).

## Why conservative

A scene accepted at a low coverage gives a city map with large unobserved areas. The project does not show absence as
absence. Accepting only scenes with at least half of the city observed keeps the validated zone meaningful.

## Consequences

- 56 of 88 scenes are accepted for Barranquilla over the year; 32 are rejected with DQ-520.
- Scenes between 10% and 50% are rejected. They remain in the `rejected` zone with their measured percentage.

## Evidence still needed

- Re-evaluate 50% after the first full year of scenes; a change is a new rules version (decision required).
