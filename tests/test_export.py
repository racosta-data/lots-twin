import numpy as np
from rasterio.transform import from_origin

from lots_twin.pipeline.export import mask_to_geojson

# Origin in UTM 18N near Barranquilla (about lon -74.85, lat 10.97).
TRANSFORM = from_origin(520000, 1213000, 20, 20)


def test_one_block_of_observed_pixels_is_one_polygon() -> None:
    mask = np.zeros((4, 4), dtype=np.uint8)
    mask[1:3, 1:3] = 1
    out = mask_to_geojson(mask, TRANSFORM, 32618)
    assert len(out["features"]) == 1
    coords = out["features"][0]["geometry"]["coordinates"][0]
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    assert -74.9 < min(lons) < max(lons) < -74.7
    assert 10.9 < min(lats) < max(lats) < 11.1


def test_zeros_are_never_exported() -> None:
    mask = np.zeros((3, 3), dtype=np.uint8)
    assert mask_to_geojson(mask, TRANSFORM, 32618)["features"] == []


def test_two_separate_blocks_are_two_polygons() -> None:
    mask = np.zeros((5, 5), dtype=np.uint8)
    mask[0, 0] = 1
    mask[4, 4] = 1
    assert len(mask_to_geojson(mask, TRANSFORM, 32618)["features"]) == 2
