import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("phase1_maze_under_test", ROOT / "scripts/phase1_maze.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_measurement_record_never_keeps_a_zone(script: ModuleType) -> None:
    rec = {
        "status": "ok",
        "histogram": {"4": 10},
        "usable_coverage_pct": 100.0,
        "md5_match": True,
        "zone": "validated",
        "code": None,
        "ctx": object(),
        "vector": object(),
    }
    kept = script.facts_record(rec)
    assert "zone" not in kept and "code" not in kept and "ctx" not in kept and "vector" not in kept
    assert kept == {"status": "ok", "histogram": {"4": 10}, "usable_coverage_pct": 100.0, "md5_match": True}


def test_an_error_record_keeps_its_reason(script: ModuleType) -> None:
    assert script.facts_record({"status": "error", "error": "timeout"}) == {"status": "error", "error": "timeout"}
