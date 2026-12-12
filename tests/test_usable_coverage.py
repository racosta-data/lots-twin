from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import transform_geom

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.usable_coverage import NOT_OBSERVED, OBSERVED, usable_coverage, usable_coverage_in_city


@pytest.mark.parametrize("cls", sorted(OBSERVED))
def test_observed_classes_count_as_observed(cls: int) -> None:
    assert usable_coverage([cls]) == 100.0


@pytest.mark.parametrize("cls", sorted(NOT_OBSERVED))
def test_excluded_classes_do_not_count(cls: int) -> None:
    assert usable_coverage([cls]) == 0.0


def test_water_vegetation_and_bare_soil_are_observed() -> None:
    assert usable_coverage([4, 5, 6]) == 100.0  # vegetation, bare soil, water: the contract says they are observed


def test_the_mix_is_the_share_of_observed_pixels() -> None:
    assert usable_coverage([4, 4, 9, 9]) == 50.0
    assert usable_coverage([4, 3, 8, 6]) == 50.0


def test_no_pixels_is_unknown_not_zero() -> None:
    assert usable_coverage([]) is None


def test_an_unknown_class_is_a_contract_error() -> None:
    with pytest.raises(ContractError, match="not a known"):
        usable_coverage([4, 12])


def test_the_two_sets_cover_every_class_exactly_once() -> None:
    assert OBSERVED.isdisjoint(NOT_OBSERVED)
    assert set(range(12)) == OBSERVED | NOT_OBSERVED


# ---- the raster reader, on a synthetic GeoTIFF in UTM 18N (EPSG:32618), 20 m pixels
def make_scl(path: Path, left_class: int, right_class: int) -> Path:

    data = np.full((10, 10), left_class, dtype="uint8")
    data[:, 5:] = right_class
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=10,
        height=10,
        count=1,
        dtype="uint8",
        crs=CRS.from_epsg(32618),
        transform=from_origin(500000, 1200000, 20, 20),
    ) as dst:
        dst.write(data, 1)
    return path


def lonlat_box(x0: float, y0: float, x1: float, y1: float) -> tuple[tuple[float, float], ...]:
    ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    geom = transform_geom(CRS.from_epsg(32618), "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})
    return tuple((float(x), float(y)) for x, y in geom["coordinates"][0])


def test_the_city_on_the_observed_half_is_fully_usable(tmp_path: Path) -> None:
    scl = make_scl(tmp_path / "scl.tif", left_class=4, right_class=9)
    left_half = lonlat_box(500001, 1199801, 500099, 1199999)  # contains the centres of columns 0 to 4, all observed
    assert usable_coverage_in_city(scl, left_half) == 100.0


def test_a_polygon_over_both_halves_gives_their_mix(tmp_path: Path) -> None:
    scl = make_scl(tmp_path / "scl.tif", left_class=4, right_class=9)
    whole = lonlat_box(500001, 1199801, 500199, 1199999)  # contains the centres of all 10 columns
    assert usable_coverage_in_city(scl, whole) == 50.0


def test_a_polygon_outside_the_raster_has_no_pixels_and_is_unknown(tmp_path: Path) -> None:
    scl = make_scl(tmp_path / "scl.tif", left_class=4, right_class=9)
    outside = lonlat_box(600000, 1000000, 600100, 1000100)
    assert usable_coverage_in_city(scl, outside) is None


def test_a_pixel_is_counted_only_when_its_centre_is_inside_the_city(tmp_path: Path) -> None:
    # The box starts at x = 500015: column 0 (centre 500010) is outside, so it must not count.
    # Columns 1-4 are observed (class 4) and columns 5-9 are cloud (class 9): 4 of 9 = 44.44.
    scl = make_scl(tmp_path / "scl.tif", left_class=4, right_class=9)
    box = lonlat_box(500015, 1199801, 500199, 1199999)
    assert usable_coverage_in_city(scl, box) == 44.44


def test_dark_area_and_unclassified_are_not_observed() -> None:
    # Decision 0009: conservative. A dark or undecided pixel is never shown as observed.
    assert usable_coverage([2]) == 0.0
    assert usable_coverage([7]) == 0.0
    assert usable_coverage([4, 7]) == 50.0
