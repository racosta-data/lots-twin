import importlib.util
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import transform as warp_transform

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mod() -> ModuleType:
    spec = importlib.util.spec_from_file_location("inspect_pixels_under_test", ROOT / "scripts/inspect_pixels.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_raster(path: Path) -> None:
    """A 4 x 4 raster, 10 m, with the value 10*row + col, in UTM 18N."""
    data = np.add.outer(np.arange(4) * 10, np.arange(4))
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        dtype="uint16",
        crs=CRS.from_epsg(32618),
        transform=from_origin(500000, 1200000, 10, 10),
    ) as dst:
        dst.write(data.astype("uint16"), 1)


def lonlat_of(path: Path, row: int, col: int) -> tuple[float, float]:
    with rasterio.open(path) as src:
        x, y = src.xy(row, col)
    lon, lat = warp_transform(CRS.from_epsg(32618), "EPSG:4326", [x], [y])
    return lon[0], lat[0]


def test_sample_returns_the_value_at_the_point(mod: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "r.tif"
    make_raster(path)
    lon, lat = lonlat_of(path, 2, 3)
    assert mod.sample(path, lon, lat) == 23


def test_a_point_outside_the_raster_gives_none(mod: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "r.tif"
    make_raster(path)
    assert mod.sample(path, -70.0, 5.0) is None


def test_the_scl_names_cover_every_class(mod: ModuleType) -> None:
    assert sorted(mod.SCL_NAMES) == list(range(12))
