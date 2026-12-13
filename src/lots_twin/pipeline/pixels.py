"""Per-pixel observation counts of the validated scenes (decision 0011).

A pixel is observed by a scene when its SCL class is observed (decision 0009) and it lies inside the municipality.
Counts are kept per pixel. The threshold (two observations by default) is applied when the map is published, so a
change of threshold never needs a new download.
"""

from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.crs import CRS

from ..domain.errors import ContractError
from .usable_coverage import OBSERVED

MIN_OBSERVATIONS = 2


def observed_mask(scl: np.ndarray, city: np.ndarray) -> np.ndarray:
    """Boolean mask: pixels of one scene that are observed and inside the municipality."""
    if scl.shape != city.shape:
        raise ContractError("the SCL raster and the municipality mask differ in shape")
    inside: np.ndarray = np.isin(scl, sorted(OBSERVED)) & city
    return inside


class ObservationCounter:
    """Running count of observations per pixel, with the names of the scenes that were added."""

    def __init__(self, shape: tuple[int, int]) -> None:
        self.counts = np.zeros(shape, dtype=np.uint16)
        self.scenes: list[str] = []

    def add(self, name: str, observed: np.ndarray) -> None:
        if observed.dtype != bool or observed.shape != self.counts.shape:
            raise ContractError("an observation mask must be boolean and match the grid")
        if name in self.scenes:
            raise ContractError(f"scene {name} was already added")
        self.counts += observed.astype(np.uint16)
        self.scenes.append(name)

    def at_least(self, n: int = MIN_OBSERVATIONS) -> np.ndarray:
        return self.counts >= n


def exactly_one(counts: np.ndarray, city: np.ndarray) -> int:
    """Pixels of the municipality observed by exactly one scene: the cases the threshold decides."""
    return int(((counts == 1) & city).sum())


def save_checkpoint(path: Path, counter: ObservationCounter) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, counts=counter.counts, scenes=np.array(counter.scenes, dtype=str))
    tmp.replace(path)


def load_checkpoint(path: Path, shape: tuple[int, int]) -> ObservationCounter:
    counter = ObservationCounter(shape)
    if not path.exists():
        return counter
    data = np.load(path)
    if data["counts"].shape != shape:
        raise ContractError("the checkpoint was made on another grid")
    counter.counts = data["counts"].astype(np.uint16)
    counter.scenes = [str(s) for s in data["scenes"]]
    return counter


def write_counts(path: Path, counts: np.ndarray, transform: rasterio.Affine, crs: CRS) -> None:
    """Write the counts as a one-band GeoTIFF on the scene grid (uint16, 0 means no observation)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=counts.shape[1],
        height=counts.shape[0],
        count=1,
        dtype="uint16",
        crs=crs,
        transform=transform,
    ) as dst:
        dst.write(counts, 1)


def same_grid(grid: dict[str, Any], transform: rasterio.Affine, shape: tuple[int, int], crs_epsg: int | None) -> bool:
    """True if a scene lies on the grid recorded for the run: same shape, same transform, same CRS."""
    return (
        list(grid["shape"]) == list(shape)
        and [round(v, 6) for v in list(transform)[:6]] == [round(v, 6) for v in grid["transform"]]
        and grid["crs"] == crs_epsg
    )
