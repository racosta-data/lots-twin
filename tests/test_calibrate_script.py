import importlib.util
import json
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

from lots_twin.pipeline import cdse
from lots_twin.pipeline.calibration import save_results
from tests.conftest import ROOT
from tests.test_footprint import CITY

COVER = "geography'SRID=4326;POLYGON ((-75.5 12.5, -74.0 12.5, -74.0 10.0, -75.5 10.0, -75.5 12.5))'"
NAMES = [f"S2B_MSIL2A_2025122{i}T153629_N0511_R068_T18PWT_2025122{i}T204954.SAFE" for i in range(1, 4)]


def product(name: str, pid: str, md5: str) -> dict:
    return {
        "Name": name,
        "Id": pid,
        "ContentLength": 650_000_000,
        "ContentDate": {"Start": "2025-12-26T15:36:29Z"},
        "Checksum": [{"Algorithm": "MD5", "Value": md5}],
        "Footprint": COVER,
    }


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("calibrate_c3_under_test", ROOT / "scripts/calibrate_c3.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SCRATCH = tmp_path / "scratch"
    products = [product(NAMES[0], "id-0", "m0"), product(NAMES[1], "id-1", "m1"), product(NAMES[2], "id-2", "m2")]
    monkeypatch.setattr(module, "search", lambda months: products)
    monkeypatch.setattr(module, "read_municipality", lambda path, code: CITY)
    return module


def fake_login(self: cdse.LoginSession, user: str, pwd: str) -> None:
    """A login that never expires during the test, so the script does not try to renew over the network."""
    self.access, self.refresh, self.expires_at = "tok", "r1", float("inf")


def fake_download(md5_for: dict[str, str]):
    def download(pid: str, token: str, dest: Path) -> dict:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("x/IMG_DATA/R20m/T18PWT_SCL_20m.jp2", b"")
        return {"path": str(dest), "bytes": 1, "seconds": 0.1, "md5": md5_for[pid]}

    return download


def test_dry_run_downloads_nothing_and_reports_the_volume(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["calibrate_c3.py", "--dry-run", "--results", str(tmp_path / "c3.json")])
    monkeypatch.setattr(cdse, "download_with_md5", lambda *a, **k: pytest.fail("must not download in a dry run"))
    assert script.main() == 0
    assert "covering scenes to read: 3" in capsys.readouterr().out


def test_nothing_is_downloaded_unless_the_user_types_si(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["calibrate_c3.py", "--results", str(tmp_path / "c3.json")])
    monkeypatch.setattr("builtins.input", lambda prompt="": "no")
    monkeypatch.setattr(cdse, "download_with_md5", lambda *a, **k: pytest.fail("must not download without SI"))
    assert script.main() == 0
    assert "cancelled" in capsys.readouterr().out


def test_a_full_run_records_each_scene_and_keeps_no_zip(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = tmp_path / "c3.json"
    monkeypatch.setattr(sys, "argv", ["calibrate_c3.py", "--results", str(results)])
    monkeypatch.setattr("builtins.input", lambda prompt="": "SI")
    monkeypatch.setenv("CDSE_USERNAME", "u@x.org")
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt="": "pw")
    monkeypatch.setattr(cdse.LoginSession, "login", fake_login)
    monkeypatch.setattr(cdse, "download_with_md5", fake_download({"id-0": "m0", "id-1": "m1", "id-2": "WRONG"}))
    monkeypatch.setattr(script, "measure", lambda z, n: 99.0)
    assert script.main() == 0
    scenes = json.loads(results.read_text(encoding="utf-8"))["scenes"]
    assert scenes[NAMES[0]]["status"] == "ok"
    assert scenes[NAMES[2]]["status"] == "md5 mismatch"
    assert not list((tmp_path / "scratch").glob("*.zip"))


def test_a_resumed_run_does_not_read_recorded_scenes_again(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = tmp_path / "c3.json"
    save_results(results, {NAMES[0]: {"status": "ok", "usable_coverage_pct": 99.0}})
    monkeypatch.setattr(sys, "argv", ["calibrate_c3.py", "--results", str(results)])
    monkeypatch.setattr("builtins.input", lambda prompt="": "SI")
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt="": "pw")
    monkeypatch.setenv("CDSE_USERNAME", "u@x.org")
    monkeypatch.setattr(cdse.LoginSession, "login", fake_login)
    asked: list[str] = []
    monkeypatch.setattr(
        cdse,
        "download_with_md5",
        lambda pid, token, dest: asked.append(pid) or fake_download({"id-1": "m1", "id-2": "m2"})(pid, token, dest),
    )
    monkeypatch.setattr(script, "measure", lambda z, n: 90.0)
    script.main()
    assert "id-0" not in asked and sorted(asked) == ["id-1", "id-2"]
