# 0017. Auditing measured heights in the viewer (16 dic 2026)

Maintainer: `racosta-data`. Status: proposed, pending maintainer approval.

## Decision

1. Every drawn 3D building shows its OSM way id and its measured height on click, with the source named.
2. The coverage (measured buildings of total buildings) is carried by the publication manifest in a later decision; the viewer reads only published artifacts.
3. No height is ever estimated or typed by hand. Finding a measured external source (cadastre or sensor) is a separate task.

## Why

A height the user cannot trace back to its source is not a measurement. The click makes each 3D building auditable,
and the coverage line states how little of the city has a measured height.
