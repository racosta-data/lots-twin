"""The publication of the twin (decisions 0010 and 0011).

It reads only a zones file named zones-current.json, applies the minimum of observations to the per-pixel counts, and
writes the observed mask with its provenance. It never reads facts.json for zones.
"""

from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.transform import Affine

from ..domain.errors import ContractError
from .pixels import MIN_OBSERVATIONS
from .usable_coverage import OBSERVED

ZONES_NAME = "zones-current.json"
# Version of the manifest contract (decision 0015). A reader refuses any other value.
MANIFEST_SCHEMA = "lots-twin/publication-manifest/v1"


def check_zones_path(path: Path) -> None:
    """Refuse anything that is not the current zones file (decision 0010)."""
    if path.name != ZONES_NAME:
        raise ContractError(f"the publication reads only {ZONES_NAME}, not {path.name}")
    if "facts" in path.name.lower():
        raise ContractError("facts.json holds measurements, not zones")


def validated_scenes(zones: dict[str, Any]) -> list[str]:
    return sorted(name for name, rec in zones.items() if rec.get("zone") == "validated")


def observed_mask(counts: np.ndarray, city: np.ndarray, minimum: int = MIN_OBSERVATIONS) -> np.ndarray:
    """1 where the pixel is inside the city and observed by at least `minimum` validated scenes, else 0."""
    if minimum < 1:
        raise ContractError("the minimum number of observations must be at least 1")
    mask: np.ndarray = ((counts >= minimum) & city).astype(np.uint8)
    return mask


def build_manifest(
    zones: dict[str, Any],
    window: dict[str, str],
    city_pixels: int,
    observed_pixels: int,
    minimum: int = MIN_OBSERVATIONS,
) -> dict[str, Any]:
    """Provenance of the map: the scenes used, the window, the threshold and the classes that count as observed."""
    scenes = validated_scenes(zones)
    if not scenes:
        raise ContractError("no validated scene in the zones file: nothing to publish")
    return {
        "schema": MANIFEST_SCHEMA,
        "source_zones": ZONES_NAME,
        "validated_scenes": len(scenes),
        "scenes": scenes,
        "window": window,
        "minimum_observations": minimum,
        "observed_classes": sorted(OBSERVED),
        "city_pixels": city_pixels,
        "observed_pixels": observed_pixels,
        "unobserved_pixels": city_pixels - observed_pixels,
    }


def write_mask(path: Path, mask: np.ndarray, transform: Affine, crs_epsg: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=mask.shape[1],
        height=mask.shape[0],
        count=1,
        dtype="uint8",
        crs=CRS.from_epsg(crs_epsg),
        transform=transform,
    ) as dst:
        dst.write(mask, 1)
