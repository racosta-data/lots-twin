from datetime import date
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import transform_geom

from lots_twin.domain.errors import ContractError
from lots_twin.domain.models import Context
from lots_twin.pipeline.catalog import load_catalog
from lots_twin.pipeline.phase1 import band_max, build_context, build_vector, resolve_window, scl_histogram
from lots_twin.pipeline.product import ProductMetadata
from lots_twin.pipeline.runner import evaluate_scene

ROOT = Path(__file__).resolve().parents[1]


def meta(**over) -> ProductMetadata:
    base = {
        "product_uri": "x",
        "processing_level": "Level-2A",
        "baseline": "05.11",
        "boa_quantification_value": 10000,
        "boa_add_offsets": dict.fromkeys(range(13), -1000),
        "epsg": 32618,
        "cloudy_pixel_pct": 0.1,
        "nodata_pixel_pct": 41.0,
        "saturated_pixel_pct": 0.0,
        "bands": ("B02", "B03", "B04", "B08", "SCL"),
    }
    base.update(over)
    return ProductMetadata(**base)


def clean_context(**over) -> Context:
    args = {
        "hashes": ("abc", "abc"),
        "crs_file": 32618,
        "footprint_valid": True,
        "bbox_matches_raster": True,
        "covered_pct": 100.0,
        "max_dn": 12000,
        "usable_coverage_pct": 96.0,
    }
    args.update(over)
    return build_context(meta(), **args)


def run_maze(ctx: Context, vector: object) -> dict[str, str]:
    catalog = load_catalog(ROOT / "config/rules/v1.yaml")
    rows, zone, code = evaluate_scene("S", "08001", ctx, vector, catalog, "run", "test")
    return {r["cell"]: r["state"] for r in rows}


def valid_vector():
    return build_vector(
        {"mpio_cdpmp": "08001", "mpio_cnmbr": "BARRANQUILLA", "dpto_cnmbr": "ATLANTICO", "mpio_nano": 2025},
        True,
        date(2026, 12, 12),
    )


def test_a_clean_scene_passes_every_cell_including_c3() -> None:
    states = run_maze(clean_context(), valid_vector())
    assert set(states.values()) == {"PASS"} and len(states) == 9


def test_a_scene_with_no_usable_pixels_stops_at_c3_as_fail() -> None:
    states = run_maze(clean_context(usable_coverage_pct=0.0), valid_vector())
    assert states["C3"] == "FAIL" and states["C2"] == "PASS"


def test_a_dn_above_the_valid_maximum_fails_c2() -> None:
    states = run_maze(clean_context(max_dn=40000), valid_vector())
    assert states["C2"] == "FAIL"


def test_an_unmeasured_fact_is_unknown_not_assumed() -> None:
    states = run_maze(clean_context(max_dn=None), valid_vector())
    assert states["C2"] == "UNKNOWN"


def test_a_layer_for_another_municipality_fails_the_vector_track() -> None:
    other = build_vector(
        {"mpio_cdpmp": "05001", "mpio_cnmbr": "X", "dpto_cnmbr": "Y", "mpio_nano": 2025}, True, date(2026, 12, 12)
    )
    assert other.code_in_catalog is False


def test_the_layer_year_must_be_effective_today() -> None:
    future = build_vector(
        {"mpio_cdpmp": "08001", "mpio_cnmbr": "B", "dpto_cnmbr": "A", "mpio_nano": 2030}, True, date(2026, 12, 12)
    )
    assert future.version_effective is False


def test_scl_histogram_counts_only_pixels_inside_the_city(tmp_path: Path) -> None:
    dst_crs = CRS.from_epsg(32618)
    data = np.full((10, 10), 4, dtype="uint8")
    data[:, 5:] = 9
    path = tmp_path / "scl.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=10,
        height=10,
        count=1,
        dtype="uint8",
        crs=dst_crs,
        transform=from_origin(500000, 1200000, 20, 20),
    ) as dst:
        dst.write(data, 1)
    ring_xy = [[500001, 1199801], [500099, 1199801], [500099, 1199999], [500001, 1199999], [500001, 1199801]]
    geom = transform_geom(dst_crs, "EPSG:4326", {"type": "Polygon", "coordinates": [ring_xy]})
    ring = tuple((float(x), float(y)) for x, y in geom["coordinates"][0])
    assert scl_histogram(path, ring) == {4: 50}  # 5 columns by 10 rows, all class 4


def test_band_max_ignores_nodata_and_reads_the_largest_dn(tmp_path: Path) -> None:
    path = tmp_path / "b.tif"
    data = np.array([[0, 7], [500, 12000]], dtype="uint16")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint16",
        crs=CRS.from_epsg(32618),
        transform=from_origin(0, 2, 1, 1),
    ) as dst:
        dst.write(data, 1)
    assert band_max([path]) == 12000


def test_band_max_of_empty_bands_is_unknown_not_zero(tmp_path: Path) -> None:
    path = tmp_path / "z.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint16",
        crs=CRS.from_epsg(32618),
        transform=from_origin(0, 2, 1, 1),
    ) as dst:
        dst.write(np.zeros((2, 2), dtype="uint16"), 1)
    assert band_max([path]) is None


def test_a_first_run_takes_twelve_months_ending_today() -> None:
    assert resolve_window(None, date(2026, 12, 12)) == {"start": "2025-12-17", "end": "2026-12-12"}


def test_a_stored_window_is_reused_whatever_the_day_is() -> None:
    stored = {"start": "2025-12-17", "end": "2026-12-12"}
    assert resolve_window(stored, date(2027, 3, 1)) == stored


def test_a_malformed_stored_window_is_refused() -> None:
    with pytest.raises(ContractError):
        resolve_window({"start": "2026-01-01"}, date(2026, 12, 12))
    with pytest.raises(ContractError):
        resolve_window({"start": "2026-12-01", "end": "2026-01-01"}, date(2026, 12, 12))
    with pytest.raises(ValueError):
        resolve_window({"start": "no-es-fecha", "end": "2026-12-12"}, date(2026, 12, 12))
