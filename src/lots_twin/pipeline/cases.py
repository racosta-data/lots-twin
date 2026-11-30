from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..domain.errors import ContractError
from ..domain.maze import CELL_ORDER
from ..domain.models import Context, VectorFacts


def clean_facts() -> dict[str, Any]:
    """A fresh dictionary of facts for a clean scene. Never share one between contexts (it holds a list)."""
    return {
        "scene_in_registry": False,
        "hash_published": "abc",
        "hash_received": "abc",
        "file_opens": True,
        "baseline": "05.11",
        "crs_metadata": 32618,
        "crs_file": 32618,
        "footprint_valid": True,
        "bbox_matches_raster": True,
        "covered_pct": 100.0,
        "bands": ["B02", "B03", "B04", "B08", "SCL"],
        "metadata_offset": -1000,
        "max_dn": 12000,
        "usable_coverage_pct": 96.0,
    }


def clean_vector() -> VectorFacts:
    """A territory layer that passed every check."""
    return VectorFacts(True, True, True, True)


@dataclass
class Case:
    id: str
    description: str
    ctx: Context
    vector: VectorFacts
    cells: list[str]
    zone: str
    code: str | None


def load_case(path: str | Path) -> Case:
    d = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        ctx = Context(**{**clean_facts(), **d.get("facts", {})})
        vector = VectorFacts(
            **{
                "geometry_valid": True,
                "attributes_complete": True,
                "code_in_catalog": True,
                "version_effective": True,
                **d.get("vector", {}),
            }
        )
        expected = d["expected"]
        case = Case(d["id"], d["description"], ctx, vector, expected["cells"], expected["zone"], expected.get("code"))
    except (KeyError, TypeError) as exc:
        raise ContractError(f"{path}: invalid case file ({exc})") from exc
    if len(case.cells) != len(CELL_ORDER):
        raise ContractError(f"{path}: expected {len(CELL_ORDER)} cell states, got {len(case.cells)}")
    return case


def load_cases(folder: str | Path) -> list[Case]:
    return [load_case(p) for p in sorted(Path(folder).glob("*.yaml"))]
