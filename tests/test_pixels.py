from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.pixels import (
    MIN_OBSERVATIONS,
    ObservationCounter,
    exactly_one,
    load_checkpoint,
    observed_mask,
    same_grid,
    save_checkpoint,
    write_counts,
)

CITY = np.ones((2, 3), dtype=bool)


def test_observed_classes_inside_the_city_are_observed() -> None:
    scl = np.array([[4, 5, 6], [11, 2, 7]], dtype=np.uint8)
    out = observed_mask(scl, CITY)
    assert out.tolist() == [[True, True, True], [True, False, False]]


def test_pixels_outside_the_city_never_count() -> None:
    scl = np.full((2, 3), 4, dtype=np.uint8)
    city = np.array([[True, False, False], [False, False, False]])
    assert observed_mask(scl, city).sum() == 1


def test_a_mismatched_grid_is_refused() -> None:
    with pytest.raises(ContractError):
        observed_mask(np.zeros((2, 2), dtype=np.uint8), CITY)


def test_two_observations_are_needed_by_default() -> None:
    counter = ObservationCounter((2, 3))
    counter.add("a", observed_mask(np.array([[4, 4, 9], [9, 9, 9]], dtype=np.uint8), CITY))
    counter.add("b", observed_mask(np.array([[4, 9, 9], [9, 9, 9]], dtype=np.uint8), CITY))
    kept = counter.at_least()
    assert MIN_OBSERVATIONS == 2
    assert kept.tolist() == [[True, False, False], [False, False, False]]
    assert exactly_one(counter.counts, CITY) == 1


def test_a_scene_cannot_be_counted_twice() -> None:
    counter = ObservationCounter((2, 3))
    counter.add("a", np.zeros((2, 3), dtype=bool))
    with pytest.raises(ContractError):
        counter.add("a", np.zeros((2, 3), dtype=bool))


def test_the_checkpoint_round_trips(tmp_path: Path) -> None:
    counter = ObservationCounter((2, 3))
    counter.add("a", np.ones((2, 3), dtype=bool))
    path = tmp_path / "ck.npz"
    save_checkpoint(path, counter)
    back = load_checkpoint(path, (2, 3))
    assert back.scenes == ["a"] and (back.counts == 1).all()


def test_a_checkpoint_from_another_grid_is_refused(tmp_path: Path) -> None:
    counter = ObservationCounter((2, 3))
    path = tmp_path / "ck.npz"
    save_checkpoint(path, counter)
    with pytest.raises(ContractError):
        load_checkpoint(path, (3, 3))


def test_the_counts_geotiff_round_trips_on_the_grid(tmp_path: Path) -> None:
    counts = np.array([[0, 1, 2], [3, 0, 1]], dtype=np.uint16)
    transform = from_origin(500000, 1200000, 20, 20)
    path = tmp_path / "obs.tif"
    write_counts(path, counts, transform, CRS.from_epsg(32618))
    with rasterio.open(path) as src:
        assert src.crs.to_epsg() == 32618 and src.transform == transform
        assert src.read(1).tolist() == counts.tolist()


def test_a_scene_on_another_grid_is_not_the_same_grid() -> None:
    transform = from_origin(500000, 1200000, 20, 20)
    grid = {"shape": [2, 3], "transform": list(transform)[:6], "crs": 32618}
    assert same_grid(grid, transform, (2, 3), 32618) is True
    assert same_grid(grid, from_origin(500020, 1200000, 20, 20), (2, 3), 32618) is False
    assert same_grid(grid, transform, (3, 3), 32618) is False
    assert same_grid(grid, transform, (2, 3), 32619) is False
