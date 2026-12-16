# 0015. The publication manifest carries a schema field (15 dic 2026)

Maintainer: `racosta-data`. Status: proposed, pending maintainer approval.

## Decision

1. `manifest.json` carries `"schema": "lots-twin/publication-manifest/v1"`. The version changes only with a new decision.
2. A reader (the visor in `viz/`) refuses any manifest whose schema is not one it declares. It never guesses the layout.
3. This changes the core, so it is released as `core-v1.0.2` once merged. The module-boundary test (0014) still holds.

## Why

A visual module must be able to reject data it does not understand, instead of drawing it wrong. The schema makes the
contract explicit and versioned.
