# 0013. Buildings: 2D base for all, 3D only where the height is measured (14 dic 2026)

Maintainer: `racosta-data`. Status: approved by the maintainer in conversation, 14 Dec 2026.

## Evidence

`scripts/check_osm_buildings.py` on the bounding box of Barranquilla (OpenStreetMap, ODbL):

- 311,278 buildings in the box (the box includes neighbouring municipalities; the count inside the municipality is lower).
- 995 buildings (0.32%) with a height or level count. Below the 80% threshold, so `use_real_heights` is false.
- 23.78 MB for the tags alone. The geometry is measured separately (see Open).

## Decision

1. **2D footprints for every building** are the base layer of the visor. They are the real geometry from OpenStreetMap.
2. **3D only for the buildings with a measured height** (the 995 with `height` or `building:levels`). The visor labels them
   as measured.
3. **No invented heights.** A building without a measured height is never extruded with a default value. The visor
   never shows a height that nobody measured.
4. **Heights for the rest come later from a measured source** (for example surface models from imagery). They are not
   estimated here, and they get their own decision.
5. **Vector tiles (PMTiles) for the buildings.** Decision 0012 kept GeoJSON only while the export stayed small; the
   geometry of 311 thousand buildings does not fit that rule. The format is confirmed once the geometry size is measured.
6. **Attribution** "© OpenStreetMap contributors, ODbL" is shown on the visor wherever the buildings appear.

## Open

- Geometry size of the buildings inside the municipality, measured with `out geom` on the municipality polygon. The
  size decides the tile format and the number of zoom levels.
- Restriction of the counts to the municipality polygon.

## Why

A height that was not measured is a value we invented. The 3D view is valuable only if every extruded building is a
measurement, so the visor shows the measured buildings in 3D and the rest in 2D with no invented height.

## Measured (15 Dec 2026)

Clipped to the official municipality polygon of Barranquilla (08001), from the Colombia extract of Geofabrik:

- Building ways (the official count of buildings): 249,618. Relations: 0.
- Export features (fragments of the clip, not buildings): 499,232.
- Buildings with a measured height or level count: 1,593 (0.32%). Below the 80% threshold: 2D for all, 3D only for these.
- Geometry of the export: 114 MB, 1,358,159 vertices. Decides PMTiles over GeoJSON (decision 0014).
