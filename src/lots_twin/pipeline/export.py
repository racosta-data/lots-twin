"""Export the publication mask as GeoJSON in lon/lat, for the static viewer (decision 0012).

The mask is vectorised: each connected block of observed pixels becomes one polygon. Only observed pixels are exported;
an unobserved pixel is simply absent, so the viewer never paints a gap.
"""

from typing import Any

import numpy as np
from rasterio.crs import CRS
from rasterio.features import shapes
from rasterio.transform import Affine
from rasterio.warp import transform_geom


def mask_to_geojson(mask: np.ndarray, transform: Affine, crs_epsg: int) -> dict[str, Any]:
    """FeatureCollection of the observed blocks (mask value 1), in EPSG:4326."""
    features: list[dict[str, Any]] = []
    source = CRS.from_epsg(crs_epsg)
    for geom, value in shapes(mask, mask=mask == 1, transform=transform):
        if value != 1:
            continue
        lonlat = transform_geom(source, "EPSG:4326", geom)
        features.append({"type": "Feature", "properties": {"observed": True}, "geometry": lonlat})
    return {"type": "FeatureCollection", "features": features}
