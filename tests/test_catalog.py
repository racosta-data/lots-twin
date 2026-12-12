from pathlib import Path

import pytest
import yaml

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.catalog import load_catalog
from tests.conftest import ROOT

SIM = {"C3": {"min_usable_coverage_pct": 80}}


def doc() -> dict:
    return yaml.safe_load((ROOT / "config/rules/v1.yaml").read_text(encoding="utf-8"))


def write(tmp_path: Path, content: dict | str) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(content if isinstance(content, str) else yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
    return path


def calibrated() -> dict:
    d = doc()
    d["scene_maze"]["C3"].update(status="active", params={"min_usable_coverage_pct": 75})
    d["effective_from"] = "2026-12-01"
    return d


def test_the_real_catalog_loads_with_c3_approved() -> None:
    assert load_catalog(ROOT / "config/rules/v1.yaml").version == 2


def test_a_catalog_with_c3_still_pending_refuses_to_run(tmp_path: Path) -> None:
    d = doc()
    d["scene_maze"]["C3"].update(status="pending_calibration", params={"min_usable_coverage_pct": None})
    with pytest.raises(ContractError, match="pending"):
        load_catalog(write(tmp_path, d))


def test_a_fully_calibrated_catalog_loads(tmp_path: Path) -> None:
    assert load_catalog(write(tmp_path, calibrated())).version == 2


def test_a_catalog_without_an_effective_date_is_refused(tmp_path: Path) -> None:
    d = calibrated()
    d["effective_from"] = None
    with pytest.raises(ContractError, match="effective_from"):
        load_catalog(write(tmp_path, d))


def test_overrides_need_explicit_permission() -> None:
    with pytest.raises(ContractError, match="allow_pending"):
        load_catalog(ROOT / "config/rules/v1.yaml", overrides=SIM)


def test_only_pending_cells_can_be_overridden() -> None:
    with pytest.raises(ContractError, match="not pending"):
        load_catalog(
            ROOT / "config/rules/v1.yaml", overrides={**SIM, "B3": {"min_covered_pct": 50}}, allow_pending=True
        )
    with pytest.raises(ContractError, match="unknown cell"):
        load_catalog(ROOT / "config/rules/v1.yaml", overrides={"Z9": {}}, allow_pending=True)


def test_a_status_typo_is_not_silently_accepted(tmp_path: Path) -> None:
    d = calibrated()
    d["scene_maze"]["A1"]["status"] = "activ"
    with pytest.raises(ContractError, match="status"):
        load_catalog(write(tmp_path, d))


@pytest.mark.parametrize(
    ("cell", "key", "value"),
    [
        ("A3", "supported", []),
        ("A3", "supported", "05.11"),
        ("A3", "expected_boa_add_offset", "-1000"),
        ("B3", "min_covered_pct", 120),
        ("B3", "min_covered_pct", True),
        ("C1", "required", []),
        ("C2", "max_valid_dn", 0),
        ("C2", "max_valid_dn", -5),
    ],
)
def test_bad_parameters_are_refused(tmp_path: Path, cell: str, key: str, value: object) -> None:
    d = calibrated()
    d["scene_maze"][cell]["params"][key] = value
    with pytest.raises(ContractError, match=key):
        load_catalog(write(tmp_path, d))


def test_a_threshold_outside_0_100_is_refused(tmp_path: Path) -> None:
    d = calibrated()
    d["scene_maze"]["C3"]["params"]["min_usable_coverage_pct"] = 180
    with pytest.raises(ContractError, match="min_usable_coverage_pct"):
        load_catalog(write(tmp_path, d))


@pytest.mark.parametrize("content", ["", "just text", "scene_maze: 5\nversion: 1", "version: 1\nscene_maze: {}"])
def test_corrupt_documents_are_contract_errors(tmp_path: Path, content: str) -> None:
    with pytest.raises(ContractError):
        load_catalog(write(tmp_path, content))


def test_cells_in_the_wrong_order_are_refused(tmp_path: Path) -> None:
    d = calibrated()
    d["scene_maze"] = dict(reversed(list(d["scene_maze"].items())))
    with pytest.raises(ContractError, match="order"):
        load_catalog(write(tmp_path, d))


@pytest.mark.parametrize("version", [0, "1", True, None])
def test_the_version_must_be_a_positive_integer(tmp_path: Path, version: object) -> None:
    d = calibrated()
    d["version"] = version
    with pytest.raises(ContractError, match="version"):
        load_catalog(write(tmp_path, d))
