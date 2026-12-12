import shutil
from pathlib import Path

import pytest

from lots_twin.pipeline.cli import main
from tests.conftest import ROOT


def test_simulate_matches_all_20_cases(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["simulate", "--root", str(ROOT)]) == 0
    out = capsys.readouterr().out
    assert "20 match, 0 differ" in out
    assert "decision 0008" in out


def test_simulate_fails_loudly_when_a_case_differs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "cases"
    shutil.copytree(ROOT / "tests/fixtures/cases", folder)
    text = (folder / "C04.yaml").read_text()
    (folder / "C04.yaml").write_text(text.replace("zone: rejected", "zone: validated"))
    assert main(["simulate", "--root", str(ROOT), "--fixtures", str(folder)]) == 1
    assert "19 match, 1 differ" in capsys.readouterr().out


def test_simulate_writes_once_and_refuses_to_overwrite(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "run.parquet"
    assert main(["simulate", "--root", str(ROOT), "--parquet", str(out)]) == 0
    assert main(["simulate", "--root", str(ROOT), "--parquet", str(out)]) == 2
    assert "write-once" in capsys.readouterr().out


def test_a_missing_root_is_an_error_not_a_traceback(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["simulate", "--root", str(tmp_path)]) == 2
    assert "error" in capsys.readouterr().out
