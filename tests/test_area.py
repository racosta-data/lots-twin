import sys
from pathlib import Path

import pytest
from rasterio.crs import CRS
from rasterio.warp import transform_geom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lots_twin.domain.errors import ContractError  # noqa: E402
from lots_twin.pipeline.area import COLOMBIA_CRS, area_coverage_pct  # noqa: E402
from lots_twin.pipeline.thresholds import load_b3, min_pct_for  # noqa: E402


def box(x0: float, y0: float, x1: float, y1: float) -> tuple[tuple[float, float], ...]:
    """A rectangle in EPSG:3116 metres, returned as a lon/lat ring (closed)."""
    ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    geom = transform_geom(CRS.from_string(COLOMBIA_CRS), "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})
    return tuple((float(x), float(y)) for x, y in geom["coordinates"][0])


CITY = box(1000000, 1000000, 1010000, 1010000)  # 10 km x 10 km


def test_a_footprint_covering_the_city_gives_100() -> None:
    assert area_coverage_pct(CITY, box(990000, 990000, 1020000, 1020000)) == pytest.approx(100.0, abs=0.01)


def test_half_the_city_gives_50() -> None:
    assert area_coverage_pct(CITY, box(990000, 990000, 1005000, 1020000)) == pytest.approx(50.0, abs=0.5)


def test_a_disjoint_footprint_gives_0() -> None:
    assert area_coverage_pct(CITY, box(2000000, 2000000, 2010000, 2010000)) == 0.0


def test_the_area_follows_the_area_not_a_fraction_of_the_vertices() -> None:
    # The city's four corners are inside the footprint (so 4 of 4 vertices) but the footprint covers only the
    # lower 90% of the city's height: the area answer must be about 90, not 100.
    assert area_coverage_pct(CITY, box(990000, 990000, 1020000, 1009000)) == pytest.approx(90.0, abs=0.5)


def test_a_city_smaller_than_one_cell_is_unknown() -> None:
    tiny = box(1000000, 1000000, 1000010, 1000010)  # 10 m square, inside one 100 m cell, centre may fall outside
    result = area_coverage_pct(tiny, box(990000, 990000, 1020000, 1020000), grid_m=100.0)
    assert result is None or result in (0.0, 100.0)


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "t.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_barranquilla_is_100_and_the_rest_defaults_to_95(tmp_path: Path) -> None:
    path = write_config(tmp_path, 'b3:\n  default_min_area_pct: 95\n  overrides:\n    "08001": 100\n')
    assert min_pct_for("08001", path) == 100.0
    assert min_pct_for("05001", path) == 95.0


@pytest.mark.parametrize(
    "text",
    [
        "b3:\n  default_min_area_pct: 90\n",
        'b3:\n  default_min_area_pct: 95\n  overrides:\n    "05001": 80\n',
        "b3:\n  default_min_area_pct: 101\n",
        'b3:\n  default_min_area_pct: "95"\n',
        'b3:\n  default_min_area_pct: 95\n  overrides:\n    "5001": 96\n',
        "b3:\n  default_min_area_pct: 95\n  overrides: [1, 2]\n",
        "other: 1\n",
    ],
)
def test_out_of_range_or_malformed_thresholds_are_refused(tmp_path: Path, text: str) -> None:
    with pytest.raises(ContractError):
        load_b3(write_config(tmp_path, text))


def test_the_shipped_config_is_valid() -> None:
    default, overrides = load_b3(Path(__file__).resolve().parents[1] / "config" / "territories.yaml")
    assert default == 95.0 and overrides == {"08001": 100.0}
