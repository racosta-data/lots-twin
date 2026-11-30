from collections.abc import Sequence

from .enums import DQCode, State, Zone
from .errors import ContractError
from .maze import CELL_ORDER
from .models import CellOutcome


def route_zone(outcomes: Sequence[CellOutcome]) -> tuple[Zone, DQCode | None]:
    """Precedence FAIL > UNKNOWN > validated. The code is the first one reported."""
    if len(outcomes) != len(CELL_ORDER):
        raise ContractError(f"routing needs {len(CELL_ORDER)} outcomes, got {len(outcomes)}")
    states = [o.result.state for o in outcomes]
    code = next((o.result.code for o in outcomes if o.result.code is not None), None)
    if State.FAIL in states:
        return Zone.REJECTED, code
    if State.UNKNOWN in states:
        return Zone.UNKNOWN, code
    return Zone.VALIDATED, None
