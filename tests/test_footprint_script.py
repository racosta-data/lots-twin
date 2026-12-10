import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from lots_twin.pipeline import cdse
from tests.conftest import ROOT
from tests.test_footprint import CITY

WIDE = "geography'SRID=4326;POLYGON ((-75.5 12.5, -74.0 12.5, -74.0 10.0, -75.5 10.0, -75.5 12.5))'"
NARROW = "geography'SRID=4326;POLYGON ((-74.80 10.95, -74.70 10.95, -74.70 11.05, -74.80 11.05, -74.80 10.95))'"


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "footprint_coverage_under_test", ROOT / "scripts/footprint_coverage.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    products = [
        {"Name": "S2B_MSIL2A_20251226T153629_N0511_R068_T18PWT_20251226T204954.SAFE", "Footprint": WIDE},
        {"Name": "S2A_MSIL2A_20251230T153631_N0511_R068_T18PWT_20251230T204954.SAFE", "Footprint": NARROW},
        {"Name": "S2A_MSIL2A_20251201T153631_N0511_R068_T18PWT_20251201T204954.SAFE"},
    ]
    module.real_fetch = module.fetch  # keep the real search to test its token handling
    monkeypatch.setattr(module, "fetch", lambda args: products)
    monkeypatch.setattr(module, "read_municipality", lambda path, code: CITY)
    return module


def test_the_report_counts_each_status_and_names_the_tile(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["footprint_coverage.py", "--out", str(tmp_path), "--layer", "x"])
    assert script.main() == 0
    out = capsys.readouterr().out
    assert "tiles seen: ['T18PWT']" in out
    assert "not covered" in out and "no footprint" in out
    report = json.loads(next(tmp_path.glob("footprint-*.json")).read_text(encoding="utf-8"))
    assert report["summary"] == {"products": 3, "covered": 1, "not covered": 1, "no footprint": 1}


def test_no_credentials_are_needed_and_none_are_written(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []
    monkeypatch.setattr(cdse, "search_all", lambda url, token=None, **k: (seen.append(token) or [], {}))
    args = type("A", (), {"months": 12, "top": 100})()
    script.real_fetch(args)
    assert seen == [None]  # the catalogue search runs without any token
    monkeypatch.setattr(sys, "argv", ["footprint_coverage.py", "--out", str(tmp_path), "--layer", "x"])
    script.main()
    assert "CDSE" not in next(tmp_path.glob("footprint-*.json")).read_text(encoding="utf-8")
