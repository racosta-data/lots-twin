"""B3 thresholds per municipality, from config/territories.yaml (decision 0007).

Barranquilla is 100%: the exact geometric check. Every other municipality has a default between 95% and 100%, and
an override per DIVIPOLA code may be set in the same range. Anything below 95% is refused: a lower value would
hide missing observations, which the project does not allow.
"""

from pathlib import Path
from typing import Any

import yaml

from ..domain.errors import ContractError

FLOOR_PCT = 95.0
CEILING_PCT = 100.0


def _check(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ContractError(f"{where}: threshold must be a number")
    if not FLOOR_PCT <= float(value) <= CEILING_PCT:
        raise ContractError(f"{where}: threshold {value} is outside {FLOOR_PCT} to {CEILING_PCT}: refused")
    return float(value)


def load_b3(path: str | Path) -> tuple[float, dict[str, float]]:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("b3"), dict):
        raise ContractError("territories file needs a 'b3' section")
    b3 = doc["b3"]
    default = _check(b3.get("default_min_area_pct"), "b3.default_min_area_pct")
    raw = b3.get("overrides") or {}
    if not isinstance(raw, dict):
        raise ContractError("b3.overrides must be a mapping of DIVIPOLA code to threshold")
    overrides: dict[str, float] = {}
    for code, value in raw.items():
        if not (isinstance(code, str) and len(code) == 5 and code.isdigit()):
            raise ContractError(f"override key {code!r} is not a five-digit DIVIPOLA code")
        overrides[code] = _check(value, f"b3.overrides.{code}")
    return default, overrides


def min_pct_for(code: str, path: str | Path) -> float:
    default, overrides = load_b3(path)
    return overrides.get(code, default)
