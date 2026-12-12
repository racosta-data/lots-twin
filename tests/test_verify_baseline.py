import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from lots_twin.pipeline.product import ProductMetadata

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("verify_baseline_under_test", ROOT / "scripts/verify_baseline.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def meta(baseline: str = "05.12", offsets: dict[int, int] | None = None) -> ProductMetadata:
    return ProductMetadata(
        product_uri="x",
        processing_level="Level-2A",
        baseline=baseline,
        boa_quantification_value=10000,
        boa_add_offsets=dict.fromkeys(range(13), -1000) if offsets is None else offsets,
        epsg=32618,
        cloudy_pixel_pct=0.0,
        nodata_pixel_pct=0.0,
        saturated_pixel_pct=0.0,
        bands=("B02",),
    )


def test_a_05_12_product_with_offset_minus_1000_in_every_band_passes(script: ModuleType) -> None:
    out = script.verdict(meta())
    assert out["passed"] is True and out["offsets_ok"] is True and out["bands_found"] == 13


def test_a_different_offset_in_one_band_fails(script: ModuleType) -> None:
    offsets = dict.fromkeys(range(13), -1000)
    offsets[7] = 0
    assert script.verdict(meta(offsets=offsets))["passed"] is False


def test_a_product_of_another_baseline_fails_even_with_the_right_offset(script: ModuleType) -> None:
    assert script.verdict(meta(baseline="05.11"))["passed"] is False


def test_a_missing_band_fails(script: ModuleType) -> None:
    offsets = dict.fromkeys(range(12), -1000)
    assert script.verdict(meta(offsets=offsets))["offsets_ok"] is False


def test_the_product_is_picked_by_its_05_12_name(script: ModuleType) -> None:
    products = [
        {"Name": "S2B_MSIL2A_20251226T153629_N0511_R068_T18PWT_x.SAFE", "Id": "a"},
        {"Name": "S2B_MSIL2A_20260101T153629_N0512_R068_T18PWT_x.SAFE", "Id": "b"},
    ]
    assert script.pick_product(products)["Id"] == "b"
    assert script.pick_product([products[0]]) is None
