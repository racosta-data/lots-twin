import os
from pathlib import Path

import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.cases import clean_vector
from lots_twin.pipeline.catalog import RuleCatalog
from lots_twin.pipeline.runner import evaluate_scene
from lots_twin.pipeline.storage import COLUMNS, raw_file, safe_name, scene_exists_in_raw, write_evaluations
from tests.helpers import ctx


def rows(catalog: RuleCatalog) -> list:
    return evaluate_scene("S1", "08001", ctx(), clean_vector(), catalog, "r1", "t")[0]


@pytest.mark.parametrize("name", ["../x", "a/b", ".hidden", "", "a\\b", "a..b", "x y", "/abs"])
def test_unsafe_names_are_refused(name: str) -> None:
    with pytest.raises(ContractError):
        safe_name(name)


def test_safe_names_pass() -> None:
    assert safe_name("S2B_MSIL2A_20251226T153629_N0511_R068_T18PWT_20251226T204954.SAFE")


def test_only_a_finished_file_counts_as_existing(tmp_path: Path) -> None:
    assert not scene_exists_in_raw(tmp_path, "S1")
    (tmp_path / "S1.zip.part").write_bytes(b"half")
    assert not scene_exists_in_raw(tmp_path, "S1")
    raw_file(tmp_path, "S1").write_bytes(b"done")
    assert scene_exists_in_raw(tmp_path, "S1")


def test_evaluation_files_are_write_once_and_leave_no_temp_file(tmp_path: Path, catalog: RuleCatalog) -> None:
    target = write_evaluations(rows(catalog), tmp_path / "r1.parquet")
    with pytest.raises(FileExistsError):
        write_evaluations(rows(catalog), target)
    assert sorted(os.listdir(tmp_path)) == ["r1.parquet"]


def test_rows_with_other_columns_are_refused(tmp_path: Path, catalog: RuleCatalog) -> None:
    bad = rows(catalog)
    bad[0]["extra"] = "x"
    with pytest.raises(ContractError, match="columns"):
        write_evaluations(bad, tmp_path / "x.parquet")
    missing = rows(catalog)
    del missing[0][COLUMNS[0]]
    with pytest.raises(ContractError):
        write_evaluations(missing, tmp_path / "y.parquet")
    assert os.listdir(tmp_path) == []
