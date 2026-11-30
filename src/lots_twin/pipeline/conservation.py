from collections.abc import Mapping

from ..domain.enums import DQCode, Zone
from ..domain.errors import ContractError


def check_conservation(scenes_in: int, zone_counts: Mapping[str, int]) -> None:
    """Scenes in = validated + rejected + unknown. A mismatch stops the run (DQ-560)."""
    known = {z.value for z in Zone}
    stray = set(zone_counts) - known
    if stray:
        raise ContractError(f"{DQCode.DQ_560.value}: unknown zones {sorted(stray)}")
    total = sum(zone_counts.get(z, 0) for z in known)
    if total != scenes_in:
        raise ContractError(f"{DQCode.DQ_560.value}: {scenes_in} scenes in, {total} accounted for")
