from pathlib import Path

import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.domain.models import VectorFacts
from lots_twin.pipeline.cases import clean_vector
from lots_twin.pipeline.catalog import RuleCatalog
from lots_twin.pipeline.conservation import check_conservation
from lots_twin.pipeline.determinism import stable_hash
from lots_twin.pipeline.learning import _histogram, suggest_threshold
from lots_twin.pipeline.runner import Scene, evaluate_scene, run_batch
from lots_twin.pipeline.storage import write_evaluations
from lots_twin.pipeline.views import cell_memory, drift_alerts
from tests.helpers import ctx


def scene(i: int, **facts: object) -> Scene:
    return (f"S{i}", "08001", ctx(**facts), clean_vector())


def test_conservation_passes_and_breaks(catalog: RuleCatalog) -> None:
    rows, zones = run_batch([scene(1), scene(2, scene_in_registry=True)], catalog, "r1", "t")
    assert len(rows) == 18
    assert sorted(zones.values()) == ["rejected", "validated"]
    with pytest.raises(ContractError, match="DQ-560"):
        check_conservation(3, {"validated": 1, "rejected": 1})
    with pytest.raises(ContractError, match="unknown zones"):
        check_conservation(1, {"validated": 1, "other": 1})


def test_a_duplicate_scene_id_in_one_batch_is_refused(catalog: RuleCatalog) -> None:
    with pytest.raises(ContractError, match="duplicate"):
        run_batch([scene(1), scene(1)], catalog, "r1", "t")


def test_hash_is_deterministic_and_ignores_run_and_time(catalog: RuleCatalog) -> None:
    a, _, _ = evaluate_scene("S1", "08001", ctx(), clean_vector(), catalog, "run-A", "t")
    b, _, _ = evaluate_scene("S1", "08001", ctx(), clean_vector(), catalog, "run-B", "t")
    assert a[0]["run_id"] != b[0]["run_id"]
    assert stable_hash(a) == stable_hash(b)
    b[3]["state"] = "FAIL"
    assert stable_hash(a) != stable_hash(b)


def test_the_hash_does_not_depend_on_row_order(catalog: RuleCatalog) -> None:
    rows, _ = run_batch([scene(1), scene(2, scene_in_registry=True)], catalog, "r1", "t")
    assert stable_hash(rows) == stable_hash(list(reversed(rows)))


def test_vector_facts_that_are_not_provided_block_the_track(catalog: RuleCatalog) -> None:
    rows, zone, code = evaluate_scene("S1", "08001", ctx(), VectorFacts(), catalog, "r", "t")
    assert (zone.value, code) == ("unknown", "DQ-506")
    assert {r["subreason"] for r in rows} == {"VECTOR_TRACK_FAILED"}


def test_cell_memory_and_drift_alert(tmp_path: Path, catalog: RuleCatalog) -> None:
    # 6 scenes, 4 of them with an unseen baseline: A3 fails for 4 of 6 evaluated (67% > 50%)
    scenes = [scene(i, baseline="06.00" if i < 4 else "05.11") for i in range(6)]
    rows, _ = run_batch(scenes, catalog, "run-1", "t")
    write_evaluations(rows, tmp_path / "run-1.parquet")
    pattern = str(tmp_path / "*.parquet")
    memory = {(r[0], r[1]): r[2:5] for r in cell_memory(pattern)}
    assert memory[("A3", "08001")] == (2, 4, 0)
    assert [(a[0], a[1]) for a in drift_alerts(pattern, min_scenes=5, max_fail_rate=0.5)] == [("run-1", "A3")]


def test_no_alert_when_failures_are_rare(tmp_path: Path, catalog: RuleCatalog) -> None:
    rows, _ = run_batch([scene(i, baseline="06.00" if i == 0 else "05.11") for i in range(8)], catalog, "run-1", "t")
    write_evaluations(rows, tmp_path / "run-1.parquet")
    assert drift_alerts(str(tmp_path / "*.parquet")) == []


def test_drift_parameters_are_validated(tmp_path: Path) -> None:
    for kwargs in ({"min_scenes": 0}, {"max_fail_rate": 1.5}):
        with pytest.raises(ContractError):
            drift_alerts(str(tmp_path / "*.parquet"), **kwargs)


def test_a_folder_name_with_a_quote_cannot_break_the_query(tmp_path: Path, catalog: RuleCatalog) -> None:
    folder = tmp_path / "o'brien"
    rows, _ = run_batch([scene(1)], catalog, "run-1", "t")
    write_evaluations(rows, folder / "run-1.parquet")
    assert len(cell_memory(str(folder / "*.parquet"))) == 9


# ---- threshold suggestion
def test_threshold_suggestion_finds_the_valley_and_is_only_a_proposal() -> None:
    clear, cloudy = [95, 96, 97, 98, 94, 99, 93, 96], [5, 10, 12, 8, 15, 11, 9, 14]
    suggestion = suggest_threshold([*clear, *cloudy, 55])
    assert suggestion["method"] == "valley"
    assert 15 <= suggestion["suggested"] <= 90
    assert "needs approval" in suggestion["note"]


def test_threshold_suggestion_falls_back_when_there_is_no_valley() -> None:
    suggestion = suggest_threshold([float(v) for v in range(5, 100, 5)] * 2)
    assert suggestion["method"] == "keep_25_percent"
    assert suggestion["suggested"] is not None


def test_threshold_suggestion_needs_enough_scenes() -> None:
    assert suggest_threshold([50.0, 60.0])["suggested"] is None


def test_the_value_100_is_counted() -> None:
    assert suggest_threshold([100.0] * 10)["suggested"] == 100.0


def test_histogram_puts_the_edges_in_the_first_and_last_bins() -> None:
    edges, counts = _histogram([0.0, 99.9, 100.0], 10)
    assert edges[0] == 0
    assert edges[-1] == 100
    assert (counts[0], counts[-1], sum(counts)) == (1, 2, 3)


@pytest.mark.parametrize("values", [[-1.0] * 10, [101.0] * 10, [50.0] * 9 + [True]])
def test_impossible_coverage_values_are_refused(values: list[float]) -> None:
    with pytest.raises(ContractError):
        suggest_threshold(values)


@pytest.mark.parametrize("width", [0, -10, 30])
def test_bad_bin_widths_are_refused(width: int) -> None:
    with pytest.raises(ContractError):
        suggest_threshold([50.0] * 10, bin_width=width)
