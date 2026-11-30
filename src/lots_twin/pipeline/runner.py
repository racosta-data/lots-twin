from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime

from ..domain.enums import Zone
from ..domain.errors import ContractError
from ..domain.maze import CELL_ORDER
from ..domain.models import Context, VectorFacts
from ..domain.routing import route_zone
from ..domain.vector_track import evaluate_vector_track
from .catalog import RuleCatalog
from .conservation import check_conservation

Row = dict[str, str | None]
Scene = tuple[str, str, Context, VectorFacts]


def evaluate_scene(
    scene_id: str,
    territory_code: str,
    ctx: Context,
    vector: VectorFacts,
    catalog: RuleCatalog,
    run_id: str,
    code_version: str,
    now: datetime | None = None,
) -> tuple[list[Row], Zone, str | None]:
    """Run one scene. Returns (evaluation rows, zone, dq code). Always one row per cell."""
    stamp = (now or datetime.now(UTC)).isoformat()
    outcomes = catalog.maze.evaluate(ctx, evaluate_vector_track(vector))
    zone, code = route_zone(outcomes)
    rows: list[Row] = [
        {
            "run_id": run_id,
            "scene_id": scene_id,
            "territory_code": territory_code,
            "cell": o.cell,
            "state": o.result.state.value,
            "subreason": o.result.subreason.value if o.result.subreason else None,
            "measured_value": o.result.measured,
            "threshold_applied": str(sorted(o.threshold.items())),
            "rule_version": o.rule_version,
            "dq_code": o.result.code.value if o.result.code else None,
            "code_version": code_version,
            "evaluated_at": stamp,
        }
        for o in outcomes
    ]
    return rows, zone, code.value if code else None


def run_batch(
    scenes: Sequence[Scene], catalog: RuleCatalog, run_id: str, code_version: str
) -> tuple[list[Row], dict[str, str]]:
    """Evaluate many scenes. Returns (rows, zone per scene). Checks the conservation invariant."""
    ids = [s[0] for s in scenes]
    if len(set(ids)) != len(ids):
        raise ContractError("duplicate scene_id in one batch")
    rows: list[Row] = []
    zones: dict[str, str] = {}
    for scene_id, territory, ctx, vector in scenes:
        scene_rows, zone, _ = evaluate_scene(scene_id, territory, ctx, vector, catalog, run_id, code_version)
        rows.extend(scene_rows)
        zones[scene_id] = zone.value
    check_conservation(len(scenes), Counter(zones.values()))
    if len(rows) != len(CELL_ORDER) * len(scenes):
        raise ContractError(f"expected {len(CELL_ORDER)} rows per scene, got {len(rows)} rows for {len(scenes)} scenes")
    return rows, zones
