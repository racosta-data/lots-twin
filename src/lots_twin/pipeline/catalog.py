from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..domain.errors import ContractError
from ..domain.maze import CELL_ORDER, Maze
from ..domain.rules import RULE_CLASSES

STATUSES = {"active", "pending_calibration"}


@dataclass
class RuleCatalog:
    version: int
    maze: Maze


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _non_empty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)


def _percentage_or_none(value: Any) -> bool:
    return value is None or (_is_number(value) and 0 <= value <= 100)


# (cell, parameter) -> (check, what it must be)
PARAM_CHECKS: dict[tuple[str, str], tuple[Any, str]] = {
    ("A3", "supported"): (_non_empty_list, "a non-empty list of baselines"),
    ("A3", "expected_boa_add_offset"): (lambda v: isinstance(v, int) and not isinstance(v, bool), "an integer"),
    ("B3", "min_covered_pct"): (lambda v: _is_number(v) and 0 <= v <= 100, "a number between 0 and 100"),
    ("C1", "required"): (_non_empty_list, "a non-empty list of band names"),
    ("C2", "max_valid_dn"): (lambda v: isinstance(v, int) and v > 0, "a positive integer"),
    ("C3", "min_usable_coverage_pct"): (_percentage_or_none, "null or a number between 0 and 100"),
}


def _read_document(path: str | Path) -> dict[str, Any]:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("scene_maze"), dict):
        raise ContractError("catalog needs a 'scene_maze' section")
    if not isinstance(doc.get("version"), int) or isinstance(doc["version"], bool) or doc["version"] < 1:
        raise ContractError("catalog 'version' must be an integer of 1 or more")
    return doc


def _read_cells(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cells = doc["scene_maze"]
    if list(cells) != CELL_ORDER:
        raise ContractError(f"catalog must list cells in order {CELL_ORDER}")
    for name, cell in cells.items():
        if not isinstance(cell, dict) or cell.get("status") not in STATUSES:
            raise ContractError(f"cell {name}: status must be one of {sorted(STATUSES)}")
    return {name: dict(cell) for name, cell in cells.items()}


def _apply_overrides(
    cells: dict[str, dict[str, Any]], overrides: dict[str, dict[str, Any]], allow_pending: bool
) -> dict[str, dict[str, Any]]:
    if overrides and not allow_pending:
        raise ContractError("overrides are only allowed for tests and simulations (allow_pending=True)")
    params = {name: dict(cell.get("params") or {}) for name, cell in cells.items()}
    for name, extra in overrides.items():
        if name not in cells:
            raise ContractError(f"override for unknown cell {name}")
        if cells[name]["status"] != "pending_calibration":
            raise ContractError(f"cell {name} is not pending calibration: its values cannot be overridden")
        params[name].update(extra)
    return params


def _check_params(params: dict[str, dict[str, Any]]) -> None:
    for (cell, key), (check, expected) in PARAM_CHECKS.items():
        if key not in params[cell] or not check(params[cell][key]):
            raise ContractError(f"cell {cell}: parameter '{key}' must be {expected}")


def load_catalog(
    path: str | Path, overrides: dict[str, dict[str, Any]] | None = None, allow_pending: bool = False
) -> RuleCatalog:
    """Load config/rules/*.yaml and refuse anything that is not fully calibrated.

    A cell pending calibration cannot run, and the catalog needs an effective_from date, unless a test or
    simulation passes overrides with allow_pending=True (the values are then not final).
    """
    doc = _read_document(path)
    cells = _read_cells(doc)
    params = _apply_overrides(cells, overrides or {}, allow_pending)
    pending = [
        name
        for name, cell in cells.items()
        if cell["status"] == "pending_calibration" and name not in (overrides or {})
    ]
    if pending:
        raise ContractError(f"cells pending calibration: {pending}")
    if not allow_pending and doc.get("effective_from") is None:
        raise ContractError("catalog has no effective_from date: it is not effective yet")
    params["C2"]["expected_boa_add_offset"] = params["A3"].get("expected_boa_add_offset")
    _check_params(params)
    version = doc["version"]
    rules = [RULE_CLASSES[name](params[name]) for name in CELL_ORDER]
    return RuleCatalog(version, Maze(rules, dict.fromkeys(CELL_ORDER, version), params))
