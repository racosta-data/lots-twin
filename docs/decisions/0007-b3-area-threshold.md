# 0007. B3 threshold by area for municipalities other than Barranquilla (10 dic 2026)

Maintainer: `racosta-data`. Approved in conversation on 10 Dec 2026: 95% floor, area measured on a grid.

## Decision

- **Barranquilla (08001): 100%**, unchanged. Measured with the exact geometric check (vertices and edge crossings),
  because a grid can report 99.9% for a city that is fully covered when a border cell only grazes it.
- **Every other municipality: a threshold between 95% and 100%**, default 95%, overridable per DIVIPOLA code in
  `config/territories.yaml`. Values below 95% are refused by the loader.
- **Area measure below 100%:** the share of the municipality's area inside the scene footprint, on a 100 m grid in
  EPSG:3116 (MAGNA-SIRGAS / Colombia Bogota zone). A grid cell counts when its centre is inside the municipality and
  inside the footprint. Precision: about the grid size at the border.

## Conditions attached

1. **The measured percentage is always recorded.** A municipality that passes at 97% is not reported as fully
   covered. Its zone carries the measured percentage and the uncovered share, and the viewer must show that share as
   not observed, never as empty.
2. **The threshold is per territory, not in the code.** Expansion department by department sets values in
   `config/territories.yaml`, each one reviewed before it applies.

## What this does not decide

- Whether a scene at 95% to 99% is good enough for C3 (usable coverage): C3 is separate and pending calibration.
- The grid size: 100 m is a default; a finer grid changes precision and run time, and is recorded if changed.

## Evidence still needed

- The area measure on real footprints of a municipality other than Barranquilla, before any threshold below 100% is
  used for a result.
