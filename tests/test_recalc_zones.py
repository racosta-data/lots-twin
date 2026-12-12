import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def recalc_mod() -> ModuleType:
    spec = importlib.util.spec_from_file_location("recalc_zones", ROOT / "scripts/recalc_zones.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_scene_is_validated_at_or_above_the_threshold(recalc_mod: ModuleType) -> None:
    facts = {"A": {"status": "ok", "histogram": {"4": 50, "9": 50}, "zone": "validated"}}
    out = recalc_mod.recalc(facts, 50.0)
    assert out["A"]["usable_coverage_pct"] == 50.0 and out["A"]["zone"] == "validated"


def test_dark_and_unclassified_pixels_no_longer_count(recalc_mod: ModuleType) -> None:
    facts = {"B": {"status": "ok", "histogram": {"4": 40, "2": 30, "7": 30}, "zone": "validated"}}
    out = recalc_mod.recalc(facts, 50.0)
    assert out["B"]["usable_coverage_pct"] == 40.0 and out["B"]["zone"] == "rejected"


def test_scenes_without_a_measurement_are_left_out(recalc_mod: ModuleType) -> None:
    facts = {"C": {"status": "error"}, "D": {"status": "ok", "histogram": {}}}
    assert recalc_mod.recalc(facts, 50.0) == {}


def test_the_threshold_is_the_c3_rule_not_the_b3_area(recalc_mod: ModuleType) -> None:
    # C3 is 50 in the rules; the B3 area threshold for Barranquilla is 100 and must not be used here.
    assert recalc_mod.c3_threshold(ROOT / "config/rules/v1.yaml") == 50.0
