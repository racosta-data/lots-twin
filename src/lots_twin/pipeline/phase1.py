"""Phase 1: facts measured from each real covering scene, and the maze run on them.

Every fact comes from the product itself or from the official layer. A fact that cannot be measured stays None, and
the maze reports UNKNOWN there: nothing is assumed. The histogram of SCL classes inside the municipality is kept as
evidence for the decision on classes 2 and 7 (see decision 0008 and the class review).
"""

from collections import Counter
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom

from ..domain.errors import ContractError
from ..domain.models import Context, VectorFacts
from .coverage import Ring
from .product import ProductMetadata, facts_for_context


def scl_histogram(scl_path: str | Path, city: Ring) -> dict[int, int]:
    """Count of each SCL class (0 to 11) for the pixels whose centre is inside the municipality."""
    with rasterio.open(scl_path) as src:
        geom = transform_geom("EPSG:4326", src.crs, {"type": "Polygon", "coordinates": [[list(p) for p in city]]})
        mask = geometry_mask([geom], out_shape=(src.height, src.width), transform=src.transform, invert=True)
        values = src.read(1)[mask].tolist()
    return {int(k): int(v) for k, v in sorted(Counter(values).items())}


def band_max(band_paths: Sequence[str | Path]) -> int | None:
    """Largest valid DN (0 is NoData) over the given band files. None if no valid pixel is found."""
    best: int | None = None
    for path in band_paths:
        with rasterio.open(path) as src:
            data = src.read(1)
        valid = data[data > 0]
        if valid.size:
            top = int(valid.max())
            best = top if best is None else max(best, top)
    return best


def build_context(
    meta: ProductMetadata,
    *,
    hashes: tuple[str | None, str | None],
    crs_file: int | None,
    footprint_valid: bool | None,
    bbox_matches_raster: bool | None,
    covered_pct: float | None,
    max_dn: int | None,
    usable_coverage_pct: float | None,
) -> Context:
    """The maze facts of one scene. The product metadata supplies baseline, bands and metadata offset."""
    from_metadata = facts_for_context(meta)
    return Context(
        scene_in_registry=False,
        hash_published=hashes[0],
        hash_received=hashes[1],
        file_opens=True,
        baseline=from_metadata["baseline"],
        crs_metadata=meta.epsg,
        crs_file=crs_file,
        footprint_valid=footprint_valid,
        bbox_matches_raster=bbox_matches_raster,
        covered_pct=covered_pct,
        bands=from_metadata["bands"],
        metadata_offset=from_metadata["metadata_offset"],
        max_dn=max_dn,
        usable_coverage_pct=usable_coverage_pct,
    )


def build_vector(props: dict[str, Any], geometry_valid: bool, today: date) -> VectorFacts:
    """The three layer checks, from the municipality record. Absent values are False, never assumed."""
    needed = ("mpio_cdpmp", "mpio_cnmbr", "dpto_cnmbr")
    year = props.get("mpio_nano")
    effective = isinstance(year, int) and 2025 <= year <= today.year
    return VectorFacts(
        geometry_valid=geometry_valid,
        attributes_complete=all(bool(props.get(k)) for k in needed),
        code_in_catalog=props.get("mpio_cdpmp") == "08001",
        version_effective=effective,
    )


def resolve_window(stored: dict[str, str] | None, today: date, months: int = 12) -> dict[str, str]:
    """The search window of a run. Fixed the first time and reused afterwards, so a rerun sees the same scenes."""
    if stored is None:
        start = today - timedelta(days=30 * months)
        return {"start": start.isoformat(), "end": today.isoformat()}
    if set(stored) != {"start", "end"}:
        raise ContractError("the stored window must have exactly start and end")
    start, end = date.fromisoformat(stored["start"]), date.fromisoformat(stored["end"])
    if start >= end:
        raise ContractError("the stored window must start before it ends")
    return {"start": start.isoformat(), "end": end.isoformat()}
