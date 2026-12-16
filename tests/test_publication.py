from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.publication import (
    build_manifest,
    check_zones_path,
    observed_mask,
    validated_scenes,
    write_mask,
)

CITY = np.ones((2, 3), dtype=bool)


def test_the_zones_file_is_accepted() -> None:
    check_zones_path(Path("data/phase1/zones-current.json"))


def test_facts_and_other_files_are_refused() -> None:
    with pytest.raises(ContractError):
        check_zones_path(Path("data/phase1/facts.json"))
    with pytest.raises(ContractError):
        check_zones_path(Path("data/phase1/zones-old.json"))


def test_only_validated_scenes_are_listed() -> None:
    zones = {"a": {"zone": "validated"}, "b": {"zone": "rejected"}, "c": {"zone": "validated"}}
    assert validated_scenes(zones) == ["a", "c"]


def test_the_default_minimum_is_two_observations() -> None:
    counts = np.array([[0, 1, 2], [3, 0, 1]], dtype=np.uint16)
    assert observed_mask(counts, CITY).tolist() == [[0, 0, 1], [1, 0, 0]]


def test_pixels_outside_the_city_never_count() -> None:
    counts = np.full((2, 3), 5, dtype=np.uint16)
    city = np.array([[True, False, False], [False, False, False]])
    assert observed_mask(counts, city).sum() == 1


def test_a_minimum_below_one_is_refused() -> None:
    with pytest.raises(ContractError):
        observed_mask(np.zeros((2, 3), dtype=np.uint16), CITY, minimum=0)


def test_the_manifest_records_its_provenance() -> None:
    zones = {"a": {"zone": "validated"}, "b": {"zone": "rejected"}}
    m = build_manifest(zones, {"start": "2025-12-17", "end": "2026-12-12"}, city_pixels=100, observed_pixels=97)
    assert m["validated_scenes"] == 1 and m["scenes"] == ["a"]
    assert m["minimum_observations"] == 2 and m["unobserved_pixels"] == 3
    assert m["source_zones"] == "zones-current.json"
    assert m["schema"] == "lots-twin/publication-manifest/v1"


def test_an_empty_publication_is_refused() -> None:
    with pytest.raises(ContractError):
        build_manifest({"b": {"zone": "rejected"}}, {"start": "a", "end": "b"}, 10, 5)


def test_the_mask_round_trips_on_the_grid(tmp_path: Path) -> None:
    mask = np.array([[0, 1, 1], [1, 0, 0]], dtype=np.uint8)
    transform = from_origin(500000, 1200000, 20, 20)
    path = tmp_path / "m.tif"
    write_mask(path, mask, transform, 32618)
    with rasterio.open(path) as src:
        assert src.read(1).tolist() == mask.tolist() and src.transform == transform
