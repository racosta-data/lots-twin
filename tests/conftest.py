from pathlib import Path

import pytest

from lots_twin.pipeline.catalog import RuleCatalog, load_catalog

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def catalog() -> RuleCatalog:
    return load_catalog(ROOT / "config/rules/v1.yaml")
