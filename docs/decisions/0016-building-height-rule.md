# 0016. Heights for the 3D layer: only the explicit measured height (16 dic 2026)

Maintainer: `racosta-data`. Status: proposed, pending maintainer approval.

## Measured (Barranquilla, clipped to the official polygon)

- Buildings, counted once as polygons: 249,617 (official count of ways: 249,618).
- With an explicit `height` tag: 15. Earlier counts of 29 included each building twice (outline and polygon).
- With only `building:levels`: counted by the corrected inventory, not converted.

## Decision

1. The 3D layer draws a building in 3D only when its own `height` tag is a plain positive metre value, read by
   `parse_height_m`. Currently 15 buildings.
2. Levels are never converted to metres. A building with only levels stays in 2D.
3. Every building without a measured height is drawn in 2D, with no default height.
4. Any future source of heights is a new decision and is shown as its own labelled layer.

## Why

A height that nobody measured is an invented value. The rule keeps the 3D layer true to the measurements, even when the
number of 3D buildings is small.
