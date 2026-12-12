import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

from tests.conftest import ROOT
from tests.helpers import SAFE, make_product_zip


@pytest.fixture
def inspect_module(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    (tmp_path / "config/rules").mkdir(parents=True)
    shutil.copy(ROOT / "config/rules/v1.yaml", tmp_path / "config/rules/v1.yaml")
    spec = importlib.util.spec_from_file_location("inspect_product_under_test", ROOT / "scripts" / "inspect_product.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    return module


def run(module: ModuleType, monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["inspect_product.py", *args])
    return int(module.main())


def put_report(root: Path, zip_path: Path, *, matches: bool = True, name: str | None = None) -> None:
    (root / "data/probes").mkdir(parents=True, exist_ok=True)
    download = {
        "path": str(zip_path.parent / (name or zip_path.name)),
        "md5": "abc",
        "published_md5": "abc",
        "md5_matches": matches,
    }
    (root / "data/probes/pr1-2026-12-07.json").write_text(json.dumps({"download": download}))


def test_a_real_shaped_product_passes_a_and_stops_at_b1_as_unknown(
    inspect_module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    zip_path = (
        make_product_zip(tmp_path / "data/raw/probe" / f"{SAFE}.zip")
        if (tmp_path / "data/raw/probe").mkdir(parents=True) is None
        else tmp_path
    )
    put_report(tmp_path, zip_path)
    assert run(inspect_module, monkeypatch) == 0
    out = capsys.readouterr().out
    for line in (
        "A1  PASS",
        "A2  PASS",
        "A3  PASS",
        "B1  UNKNOWN / MISSING_INPUT  DQ-506",
        "C3  UNKNOWN / NOT_EVALUATED",
    ):
        assert line in out
    assert "zone: unknown   code: DQ-506" in out
    assert "41.444355% of this tile has no data" in out
    assert "decision 0008" in out


def test_without_a_matching_download_report_the_hash_stays_unknown(
    inspect_module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "data/raw/probe").mkdir(parents=True)
    zip_path = make_product_zip(tmp_path / "data/raw/probe" / f"{SAFE}.zip")
    for report in (None, "mismatch", "other-file"):
        for old in (tmp_path / "data/probes").glob("*.json") if (tmp_path / "data/probes").exists() else []:
            old.unlink()
        if report == "mismatch":
            put_report(tmp_path, zip_path, matches=False)
        elif report == "other-file":
            put_report(tmp_path, zip_path, name="another.zip")
        assert run(inspect_module, monkeypatch) == 0
        out = capsys.readouterr().out
        assert "A2  UNKNOWN / MISSING_INPUT  DQ-506" in out


def test_an_explicit_path_is_used_and_a_missing_product_is_a_clear_message(
    inspect_module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(inspect_module, monkeypatch) == 2
    assert "No product found" in capsys.readouterr().out
    assert run(inspect_module, monkeypatch, str(tmp_path / "missing.zip")) == 2
    path = make_product_zip(tmp_path / "x.zip", baseline="02.14")
    assert run(inspect_module, monkeypatch, str(path)) == 0
    out = capsys.readouterr().out
    # Without a matching download report, A2 has no hash and the maze stops there: A3 is not evaluated.
    assert "A2  UNKNOWN / MISSING_INPUT  DQ-506" in out
    assert "A3  UNKNOWN / NOT_EVALUATED" in out
    # With a matching hash, A2 passes and A3 is evaluated for real: 02.14 is unsupported, so FAIL.
    put_report(tmp_path, path)
    assert run(inspect_module, monkeypatch, str(path)) == 0
    out = capsys.readouterr().out
    assert "A2  PASS" in out
    assert "A3  FAIL  DQ-531" in out
