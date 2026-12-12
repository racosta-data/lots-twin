"""Usable coverage (C3): the share of observed pixels inside the municipality, from the SCL cloud mask.

Classes follow the Sentinel-2 SCL product. An observed pixel is one of: vegetation (4), bare soil (5), water (6), snow
or ice (11). Everything else is not observed: NoData, saturated or defective, cloud shadow, medium and high cloud, thin
cirrus, dark area pixels (2) and unclassified pixels (7). Classes 2 and 7 are excluded on purpose (decision 0009):
the criterion is conservative, and they weigh little in the city (dark area never above 0.37% in any scene, unclassified
at most 8% in three scenes), so a dark or undecided pixel is never shown as observed.

The SCL values are read with rasterio, which is an optional dependency (extra "geo"). The classification itself has
no dependency and is what the maze relies on.
"""

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom

from ..domain.errors import ContractError

NODATA, SATURATED, SHADOW, MEDIUM_CLOUD, HIGH_CLOUD, CIRRUS = 0, 1, 3, 8, 9, 10
OBSERVED = frozenset({4, 5, 6, 11})
NOT_OBSERVED = frozenset({NODATA, SATURATED, SHADOW, MEDIUM_CLOUD, HIGH_CLOUD, CIRRUS, 2, 7})
VALID_CLASSES = OBSERVED | NOT_OBSERVED


def usable_coverage(classes: Iterable[int]) -> float | None:
    """Percentage (0 to 100) of observed pixels. None when there are no pixels: no pixels is unknown, not zero."""
    total = observed = 0
    for value in classes:
        if value not in VALID_CLASSES:
            raise ContractError(f"SCL class {value} is not a known Sentinel-2 class")
        total += 1
        observed += value in OBSERVED
    return None if total == 0 else round(100.0 * observed / total, 2)


def usable_coverage_in_city(scl_path: str | Path, city_ring: tuple[tuple[float, float], ...]) -> float | None:
    """Usable coverage of the municipality ring (longitude, latitude) inside one SCL raster.

    Only pixels inside the raster and inside the ring are counted. Whether the raster covers the whole ring is the
    job of rule B3 and is not checked here.
    """
    with rasterio.open(scl_path) as src:
        geom = {"type": "Polygon", "coordinates": [[list(p) for p in city_ring]]}
        in_raster_crs = transform_geom("EPSG:4326", src.crs, geom)
        mask = geometry_mask(
            [in_raster_crs], out_shape=(src.height, src.width), transform=src.transform, invert=True, all_touched=False
        )
        if not mask.any():
            return None
        values = src.read(1)[mask]
    return usable_coverage(np.asarray(values, dtype=int).tolist())
