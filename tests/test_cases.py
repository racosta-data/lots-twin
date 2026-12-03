from pathlib import Path

import pytest
import yaml

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.cases import Case, load_case, load_cases
from lots_twin.pipeline.catalog import RuleCatalog
from lots_twin.pipeline.runner import evaluate_scene

FOLDER = Path(__file__).parent / "fixtures" / "cases"
CASES = load_cases(FOLDER)


def test_there_are_20_cases() -> None:
    assert len(CASES) == 20


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_case(case: Case, catalog: RuleCatalog) -> None:
    rows, zone, code = evaluate_scene(case.id, "08001", case.ctx, case.vector, catalog, "run-test", "test")
    assert len(rows) == 9
    assert [r["state"] for r in rows] == case.cells
    assert zone.value == case.zone
    assert code == case.code


def test_cases_do_not_share_mutable_state() -> None:
    first, second = load_case(FOLDER / "C01.yaml"), load_case(FOLDER / "C02.yaml")
    assert first.ctx.bands is not None and first.ctx.bands is not second.ctx.bands


def test_a_malformed_case_is_a_contract_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        yaml.safe_dump(
            {
                "id": "X",
                "description": "d",
                "facts": {"nonsense": 1},
                "expected": {"cells": ["PASS"] * 9, "zone": "validated"},
            }
        )
    )
    with pytest.raises(ContractError):
        load_case(bad)
    short = tmp_path / "short.yaml"
    short.write_text(
        yaml.safe_dump({"id": "X", "description": "d", "expected": {"cells": ["PASS"], "zone": "validated"}})
    )
    with pytest.raises(ContractError, match="cell states"):
        load_case(short)
    missing = tmp_path / "missing.yaml"
    missing.write_text(yaml.safe_dump({"id": "X"}))
    with pytest.raises(ContractError):
        load_case(missing)
