"""Area coverage of a municipality by a scene footprint, measured on a grid in a national projected CRS.

Used only for thresholds below 100%. A threshold of 100% keeps the exact geometric check (coverage.py), because a
grid can report 99.9% for a city that is fully covered when a border pixel only grazes it.

The grid uses EPSG:3116 (MAGNA-SIRGAS / Colombia Bogota zone), one projection for the whole country, so the same
code serves every municipality. The precision is the grid size: a pixel counts when its centre is inside.
"""

import math
from typing import Any

from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import transform_geom

from .coverage import Ring

COLOMBIA_CRS = "EPSG:3116"
DEFAULT_GRID_M = 100.0


def _project(ring: Ring) -> dict[str, Any]:
    geom = {"type": "Polygon", "coordinates": [[list(p) for p in ring]]}
    projected: dict[str, Any] = transform_geom("EPSG:4326", COLOMBIA_CRS, geom)
    return projected


def area_coverage_pct(municipality: Ring, footprint: Ring, grid_m: float = DEFAULT_GRID_M) -> float | None:
    """Share (0 to 100) of the municipality's area that the footprint covers. None if the grid finds no pixel
    inside the municipality (a municipality smaller than the grid cannot be measured this way)."""
    city = _project(municipality)
    scene = _project(footprint)
    xs = [x for x, _ in city["coordinates"][0]]
    ys = [y for _, y in city["coordinates"][0]]
    left = math.floor(min(xs) / grid_m) * grid_m
    top = math.ceil(max(ys) / grid_m) * grid_m
    width = math.ceil((max(xs) - left) / grid_m)
    height = math.ceil((top - min(ys)) / grid_m)
    transform = from_origin(left, top, grid_m, grid_m)
    in_city = geometry_mask([city], out_shape=(height, width), transform=transform, invert=True)
    in_scene = geometry_mask([scene], out_shape=(height, width), transform=transform, invert=True)
    total = int(in_city.sum())
    if total == 0:
        return None
    return round(100.0 * int((in_city & in_scene).sum()) / total, 2)
