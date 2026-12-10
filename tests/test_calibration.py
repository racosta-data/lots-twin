import json
from pathlib import Path
from typing import Any

import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.calibration import (
    covered_products,
    load_results,
    pending,
    read_scene,
    save_results,
    total_bytes,
    values,
)


def product(name: str, pid: str, size: int = 650_000_000) -> dict[str, Any]:
    return {"Name": name, "Id": pid, "ContentLength": size, "ContentDate": {"Start": "2025-12-26T15:36:29Z"}}


ROWS = [{"name": "A", "status": "covered"}, {"name": "B", "status": "not covered"}, {"name": "C", "status": "covered"}]
PRODUCTS = [product("A", "id-a"), product("B", "id-b"), product("C", "id-c", 700_000_000)]


def test_only_covering_scenes_are_selected_and_sized() -> None:
    selected = covered_products(ROWS, PRODUCTS)
    assert [s["name"] for s in selected] == ["A", "C"]
    assert total_bytes(selected) == 1_350_000_000


def test_a_product_without_an_id_is_not_selected() -> None:
    assert covered_products(ROWS, [{"Name": "A"}]) == []


def test_resuming_skips_what_was_already_recorded(tmp_path: Path) -> None:
    selected = covered_products(ROWS, PRODUCTS)
    path = tmp_path / "c3.json"
    save_results(path, {"A": {"status": "ok", "usable_coverage_pct": 99.0}})
    assert [s["name"] for s in pending(selected, load_results(path))] == ["C"]


def test_a_results_file_that_is_not_ours_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c3.json"
    path.write_text(json.dumps({"other": 1}), encoding="utf-8")
    with pytest.raises(ContractError):
        load_results(path)


def test_results_are_written_atomically_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "c3.json"
    save_results(path, {"A": {"status": "ok", "usable_coverage_pct": 98.5}})
    assert load_results(path) == {"A": {"status": "ok", "usable_coverage_pct": 98.5}}
    assert not path.with_name("c3.json.part").exists()


def fake_download(published: str, got: str, fail: bool = False):
    def download(pid: str, dest: str) -> dict[str, str]:
        if fail:
            raise OSError("connection cut")
        Path(dest).write_bytes(b"zip")
        return {"md5": got, "published_md5": published}

    return download


def test_a_matching_scene_gives_its_value_and_its_zip_is_removed(tmp_path: Path) -> None:
    zip_path = tmp_path / "a.zip"
    item = {"name": "A", "id": "id-a", "date": "2025-12-26", "published_md5": "abc"}
    record = read_scene(item, fake_download("abc", "abc"), lambda z, n: 99.98, zip_path)
    assert record["status"] == "ok" and record["usable_coverage_pct"] == 99.98
    assert not zip_path.exists()


def test_a_md5_mismatch_gives_no_value(tmp_path: Path) -> None:
    item = {"name": "A", "id": "id-a", "date": "2025-12-26", "published_md5": "abc"}
    record = read_scene(item, fake_download("abc", "xyz"), lambda z, n: 99.0, tmp_path / "a.zip")
    assert record["status"] == "md5 mismatch" and "usable_coverage_pct" not in record


def test_a_scene_without_a_published_md5_gives_no_value(tmp_path: Path) -> None:
    item = {"name": "A", "id": "id-a", "date": "2025-12-26"}
    record = read_scene(item, fake_download("abc", "abc"), lambda z, n: 99.0, tmp_path / "a.zip")
    assert record["status"] == "md5 mismatch"


def test_a_failed_download_is_recorded_and_the_run_goes_on(tmp_path: Path) -> None:
    zip_path = tmp_path / "a.zip"
    item = {"name": "A", "id": "id-a", "date": "2025-12-26", "published_md5": "abc"}
    record = read_scene(item, fake_download("abc", "abc", fail=True), lambda z, n: 99.0, zip_path)
    assert record["status"] == "error" and "connection cut" in record["error"]
    assert not zip_path.exists()


def test_only_successful_values_feed_the_histogram() -> None:
    scenes = {
        "A": {"status": "ok", "usable_coverage_pct": 99.0},
        "B": {"status": "md5 mismatch"},
        "C": {"status": "error", "error": "x"},
        "D": {"status": "ok", "usable_coverage_pct": None},
    }
    assert values(scenes) == [99.0]
