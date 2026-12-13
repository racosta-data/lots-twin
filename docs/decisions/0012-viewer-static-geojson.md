# 0012. The viewer is a static page over a GeoJSON export (12 dic 2026)

Maintainer: `racosta-data`. Status: approved by the maintainer in conversation, 13 Dec 2026.

## Decision

1. **The viewer is a static page** (`viewer/index.html`, MapLibre GL 4.7.1 from a pinned CDN). No build step.
2. **The data is an export, not a service.** `scripts/export_viewer.py` turns the publication mask into
   `publication.geojson` (observed blocks only, in EPSG:4326) and copies the manifest. Both go to
   `data/publication/viewer/`, which is not versioned.
3. **Only observed pixels are exported.** An unobserved pixel is absent, so the viewer never paints a gap.
4. **GeoJSON, not PMTiles, for now.** The mask is a few thousand polygons at most. PMTiles becomes the choice only if
   the export is too large to load.
5. **Sharing is a separate decision.** Publishing the data outside the maintainer's machine is not decided here.
6. **The page is served from a folder,** because browsers block `fetch` on `file://`.

## Why

A static page with pinned libraries and no secrets is the simplest thing that shows the twin. It keeps the data where
the credentials are, and it adds no service to maintain.
