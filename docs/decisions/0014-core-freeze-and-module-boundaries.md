# 0014. Frozen core and separate visualization modules (14 dic 2026)

Maintainer: `racosta-data`. Status: approved by the maintainer in conversation, 14 Dec 2026.

## Decision

1. **The core is frozen.** The core is `lots_twin.domain` and `lots_twin.pipeline`, with every approved decision
   0001–0013 that is in `main`. It is tagged `core-v1.0.0` when this decision is merged. Changes to the core need a new
   decision and a new tag; they are never silent.
2. **Visualization is a separate module.** It lives outside the core (`viz/`) and depends on the core only through its
   published artifacts, never through its internal code:
   - `observed-min2.tif` and `manifest.json` (publication, decision 0011),
   - `zones-current.json` (decision 0010),
   - the GeoJSON or PMTiles exports of the publication.
3. **The import boundary is enforced by a test.** The core never imports `lots_twin.viz`. The visualization never
   reaches into core internals: it may use only the artifacts above. The test fails the build if either rule breaks.
4. **Versioned contracts.** Each artifact carries a `schema` field. A visualization declares the schemas it reads and
   refuses an artifact with another schema.
5. **Experiments stay outside `main`** until they are approved. An unapproved module cannot change the core, and a failed
   module cannot block the core's CI.

6. **Revises decision 0012.** Vector tiles in PMTiles replace the GeoJSON export for the visualization. The export is
   still written, but only for tests and small checks. Approved by the maintainer in conversation, 14 Dec 2026.

## Why

A visual layer changes often and fails in ways that have nothing to do with the data. Keeping it outside the frozen core
means a broken map never breaks a measurement, and the core stays trustworthy.
