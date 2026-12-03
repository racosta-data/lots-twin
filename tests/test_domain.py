import pytest

from lots_twin.domain.enums import DQCode, State, Subreason, Zone
from lots_twin.domain.errors import ContractError
from lots_twin.domain.maze import CELL_ORDER, Maze
from lots_twin.domain.models import CellOutcome, Context, Result, VectorFacts
from lots_twin.domain.routing import route_zone
from lots_twin.domain.rules import RULE_CLASSES
from lots_twin.domain.vector_track import evaluate_vector_track
from tests.helpers import ctx

PARAMS = {
    "A3": {"supported": ["05.11"]},
    "B3": {"min_covered_pct": 100},
    "C1": {"required": ["B02", "SCL"]},
    "C2": {"expected_boa_add_offset": -1000, "max_valid_dn": 32767},
    "C3": {"min_usable_coverage_pct": 80},
}


def rule(cell: str):
    return RULE_CLASSES[cell](PARAMS.get(cell, {}))


# ---- every missing input is UNKNOWN / DQ-506, never a guess (the core rule of the project)
MISSING = [
    ("A1", "scene_in_registry"),
    ("A2", "hash_published"),
    ("A2", "hash_received"),
    ("A2", "file_opens"),
    ("A3", "baseline"),
    ("B1", "crs_metadata"),
    ("B1", "crs_file"),
    ("B2", "footprint_valid"),
    ("B2", "bbox_matches_raster"),
    ("B3", "covered_pct"),
    ("C1", "bands"),
    ("C2", "metadata_offset"),
    ("C2", "max_dn"),
    ("C3", "usable_coverage_pct"),
]


@pytest.mark.parametrize(("cell", "fact"), MISSING)
def test_missing_input_is_unknown(cell: str, fact: str) -> None:
    result = rule(cell).evaluate(ctx(**{fact: None}))
    assert (result.state, result.subreason, result.code) == (State.UNKNOWN, Subreason.MISSING_INPUT, DQCode.DQ_506)


@pytest.mark.parametrize("cell", CELL_ORDER)
def test_clean_scene_passes_every_cell(cell: str) -> None:
    assert rule(cell).evaluate(ctx(baseline="05.11")).state is State.PASS


# ---- exact boundaries
@pytest.mark.parametrize(
    ("cell", "fact", "value", "state"),
    [
        ("B3", "covered_pct", 100.0, State.PASS),
        ("B3", "covered_pct", 99.99, State.FAIL),
        ("C3", "usable_coverage_pct", 80.0, State.PASS),
        ("C3", "usable_coverage_pct", 79.99, State.FAIL),
        ("C2", "max_dn", 32767, State.PASS),
        ("C2", "max_dn", 32768, State.FAIL),
        ("C2", "metadata_offset", -1000, State.PASS),
        ("C2", "metadata_offset", -999, State.FAIL),
        ("A2", "file_opens", False, State.FAIL),
        ("A2", "hash_received", "other", State.FAIL),
        ("A1", "scene_in_registry", True, State.FAIL),
        ("B1", "crs_file", 32619, State.FAIL),
        ("B2", "footprint_valid", False, State.FAIL),
        ("B2", "bbox_matches_raster", False, State.FAIL),
        ("C1", "bands", ["B02"], State.FAIL),
        ("A3", "baseline", "05.99", State.FAIL),
    ],
)
def test_boundaries(cell: str, fact: str, value: object, state: State) -> None:
    assert rule(cell).evaluate(ctx(**{fact: value})).state is state


def test_c3_without_a_threshold_is_a_contract_error() -> None:
    with pytest.raises(ContractError):
        RULE_CLASSES["C3"]({"min_usable_coverage_pct": None}).evaluate(ctx())


# ---- an impossible measurement is an error, never a rule result
@pytest.mark.parametrize("fact", ["covered_pct", "usable_coverage_pct"])
@pytest.mark.parametrize("value", [-0.1, 100.1, 250, True, "90"])
def test_impossible_percentages_are_rejected(fact: str, value: object) -> None:
    with pytest.raises(ContractError):
        ctx(**{fact: value})


def test_bands_must_be_names() -> None:
    with pytest.raises(ContractError):
        Context(bands=[1, 2])  # type: ignore[list-item]


# ---- Result carries only the combinations the contract allows
@pytest.mark.parametrize(
    "args",
    [
        (State.PASS, None, "x", DQCode.DQ_530),
        (State.PASS, Subreason.MISSING_INPUT, "x", None),
        (State.FAIL, None, "x", None),
        (State.FAIL, Subreason.MISSING_INPUT, "x", DQCode.DQ_530),
        (State.UNKNOWN, None, "x", None),
        (State.UNKNOWN, Subreason.NOT_EVALUATED, "x", DQCode.DQ_506),
        (State.UNKNOWN, Subreason.MISSING_INPUT, "x", None),
    ],
)
def test_inconsistent_results_are_refused(args: tuple) -> None:
    with pytest.raises(ContractError):
        Result(*args)


def test_consistent_results_are_accepted() -> None:
    Result(State.PASS, None, "x", None)
    Result(State.FAIL, None, "x", DQCode.DQ_530)
    Result(State.UNKNOWN, Subreason.NOT_EVALUATED, "x", None)
    Result(State.UNKNOWN, Subreason.VECTOR_TRACK_FAILED, "x", DQCode.DQ_541)


# ---- routing
def outcome(state: State, sub: Subreason | None = None, code: DQCode | None = None) -> CellOutcome:
    return CellOutcome("A1", Result(state, sub, "x", code), "A1@1")


def test_routing_precedence_and_codes() -> None:
    ok = [outcome(State.PASS)] * 9
    assert route_zone(ok) == (Zone.VALIDATED, None)
    fail = [outcome(State.FAIL, None, DQCode.DQ_530)] + [outcome(State.UNKNOWN, Subreason.NOT_EVALUATED)] * 8
    assert route_zone(fail) == (Zone.REJECTED, DQCode.DQ_530)
    unknown = [outcome(State.UNKNOWN, Subreason.MISSING_INPUT, DQCode.DQ_506)] + fail[1:]
    assert route_zone(unknown) == (Zone.UNKNOWN, DQCode.DQ_506)


def test_routing_refuses_a_wrong_number_of_outcomes() -> None:
    with pytest.raises(ContractError):
        route_zone([])


# ---- vector track: every branch
@pytest.mark.parametrize(
    ("facts", "failed", "code"),
    [
        (VectorFacts(None, True, True, True), "V1", DQCode.DQ_506),
        (VectorFacts(False, True, True, True), "V1", DQCode.DQ_541),
        (VectorFacts(True, None, True, True), "V3", DQCode.DQ_506),
        (VectorFacts(True, False, True, True), "V3", DQCode.DQ_501),
        (VectorFacts(True, True, None, True), "V4", DQCode.DQ_506),
        (VectorFacts(True, True, True, None), "V4", DQCode.DQ_506),
        (VectorFacts(True, True, False, True), "V4", DQCode.DQ_540),
        (VectorFacts(True, True, True, False), "V4", DQCode.DQ_544),
    ],
)
def test_vector_track_failures(facts: VectorFacts, failed: str, code: DQCode) -> None:
    out = evaluate_vector_track(facts)
    assert (out.open, out.failed_check, out.code) == (False, failed, code)


def test_vector_track_opens_only_when_everything_is_known_and_fine() -> None:
    assert evaluate_vector_track(VectorFacts(True, True, True, True)).open
    assert not evaluate_vector_track(VectorFacts()).open  # nothing provided is never assumed OK


# ---- maze
def maze() -> Maze:
    rules = [rule(c) for c in CELL_ORDER]
    return Maze(rules, dict.fromkeys(CELL_ORDER, 1), PARAMS)


def test_maze_stops_at_the_first_wall_and_never_reads_later_cells() -> None:
    out = maze().evaluate(ctx(baseline="05.11", scene_in_registry=True, usable_coverage_pct=None))
    assert out[0].result.state is State.FAIL
    assert all(o.result.subreason is Subreason.NOT_EVALUATED for o in out[1:])
    assert len(out) == 9


def test_maze_needs_the_nine_cells_in_order() -> None:
    with pytest.raises(ValueError, match="order"):
        Maze([rule("A2"), rule("A1")], {}, {})


def test_vector_block_marks_every_cell() -> None:
    blocked = evaluate_vector_track(VectorFacts(False, True, True, True))
    out = maze().evaluate(ctx(), blocked)
    assert {o.result.subreason for o in out} == {Subreason.VECTOR_TRACK_FAILED}
    assert {o.result.code for o in out} == {DQCode.DQ_541}
