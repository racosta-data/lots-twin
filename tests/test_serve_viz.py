import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def srv() -> ModuleType:
    spec = importlib.util.spec_from_file_location("serve_viz_under_test", ROOT / "scripts/serve_viz.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "header, span",
    [
        ("bytes=0-15", (0, 15)),
        ("bytes=100-", (100, 999)),
        ("bytes=-50", (950, 999)),
        ("bytes=900-5000", (900, 999)),
    ],
)
def test_valid_ranges_are_clipped_to_the_file(srv: ModuleType, header: str, span: tuple[int, int]) -> None:
    assert srv.parse_range(header, 1000) == span


@pytest.mark.parametrize("header", ["bytes=2000-3000", "bytes=50-10", "items=0-5", "bytes=-", ""])
def test_unsatisfiable_or_foreign_ranges_are_refused(srv: ModuleType, header: str) -> None:
    assert srv.parse_range(header, 1000) is None
