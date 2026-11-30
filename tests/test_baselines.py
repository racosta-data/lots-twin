import pytest

from lots_twin.domain.enums import State
from lots_twin.pipeline.catalog import RuleCatalog
from tests.helpers import ctx


@pytest.mark.parametrize("baseline", ["04.00", "05.00", "05.09", "05.10", "05.11", "05.12", "05.13"])
def test_observed_baselines_pass_a3(catalog: RuleCatalog, baseline: str) -> None:
    assert catalog.maze.evaluate(ctx(baseline=baseline))[2].result.state is State.PASS


@pytest.mark.parametrize("baseline", ["02.14", "03.01", "05.14", "06.00"])
def test_other_baselines_fail_a3_until_added_on_purpose(catalog: RuleCatalog, baseline: str) -> None:
    assert catalog.maze.evaluate(ctx(baseline=baseline))[2].result.state is State.FAIL
