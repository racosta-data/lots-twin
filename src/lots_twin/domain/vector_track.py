from .enums import DQCode
from .models import VectorFacts, VectorOutcome


def evaluate_vector_track(facts: VectorFacts) -> VectorOutcome:
    """V1 geometry, V3 attributes, V4 DANE code and layer version. Stops at the first check that is not true.

    A fact that is None (not provided) blocks the track with DQ-506: nothing is assumed to be fine.
    """
    checks = (
        ("V1", facts.geometry_valid, DQCode.DQ_541),
        ("V3", facts.attributes_complete, DQCode.DQ_501),
        ("V4", facts.code_in_catalog, DQCode.DQ_540),
        ("V4", facts.version_effective, DQCode.DQ_544),
    )
    for name, value, code in checks:
        if value is None:
            return VectorOutcome(False, DQCode.DQ_506, name)
        if not value:
            return VectorOutcome(False, code, name)
    return VectorOutcome(True, None, None)
