from typing import Any

from ..domain.errors import ContractError

MIN_SCENES = 10
VALLEY_RATIO = 0.5
KEEP_SHARE = 0.25


def _histogram(values: list[float], bin_width: int) -> tuple[list[int], list[int]]:
    edges = list(range(0, 101, bin_width))
    counts = [0] * (len(edges) - 1)
    for v in values:
        counts[min(int(v // bin_width), len(counts) - 1)] += 1  # 100 falls in the last bin
    return edges, counts


def _find_valley(counts: list[int]) -> int | None:
    best: int | None = None
    for i in range(1, len(counts) - 1):
        left, right = max(counts[:i]), max(counts[i + 1 :])
        if (
            left > 0
            and right > 0
            and counts[i] < VALLEY_RATIO * min(left, right)
            and (best is None or counts[i] < counts[best])
        ):
            best = i
    return best


def suggest_threshold(values: list[float], bin_width: int = 10) -> dict[str, Any]:
    """Propose a C3 threshold from observed usable_coverage values (0 to 100).

    A proposal only: it needs maintainer approval and a new rule version.
    Method 1: the emptiest interior bin that sits between two populated sides (a valley).
    Method 2 (fallback): the value that keeps at least 25% of scenes at or above it.
    """
    if bin_width <= 0 or 100 % bin_width:
        raise ContractError("bin_width must divide 100")
    if any(isinstance(v, bool) or not 0 <= v <= 100 for v in values):
        raise ContractError("usable coverage values must be between 0 and 100: an impossible measurement")
    if len(values) < MIN_SCENES:
        return {"suggested": None, "method": "none", "note": f"need at least {MIN_SCENES} scenes"}
    edges, counts = _histogram(values, bin_width)
    valley = _find_valley(counts)
    if valley is not None:
        return {
            "suggested": float(edges[valley + 1]),
            "method": "valley",
            "note": f"valley in bin {edges[valley]}-{edges[valley + 1]}; proposal, needs approval",
        }
    cut = sorted(values)[int(len(values) * (1 - KEEP_SHARE))]
    return {
        "suggested": float(cut),
        "method": "keep_25_percent",
        "note": "no clear valley; value that keeps at least 25% of scenes; proposal, needs approval",
    }
