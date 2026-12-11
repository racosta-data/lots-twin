import sys
from pathlib import Path

import pytest
from rasterio.crs import CRS
from rasterio.warp import transform_geom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lots_twin.pipeline.area import COLOMBIA_CRS  # noqa: E402
from lots_twin.pipeline.footprint import evaluate_scenes, summary  # noqa: E402
from lots_twin.pipeline.territory import Municipality  # noqa: E402


def lonlat_box(x0, y0, x1, y1):
    ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    geom = transform_geom(
        CRS.from_string(COLOMBIA_CRS),
        "EPSG:4326",
        {"type": "Polygon", "coordinates": [ring]},
    )
    return tuple((float(x), float(y)) for x, y in geom["coordinates"][0])


def wkt(ring) -> str:
    return (
        "geography'SRID=4326;POLYGON (("
        + ", ".join(f"{x} {y}" for x, y in ring)
        + "))'"
    )


CITY_RING = lonlat_box(1000000, 1000000, 1010000, 1010000)
CITY = Municipality("05001", "TEST", "TEST", ((CITY_RING,),))


def product(name, ring):
    return {"Name": name, "Footprint": wkt(ring)}


def test_a_footprint_covering_97_percent_passes_at_95_and_fails_at_100() -> None:
    scene = lonlat_box(
        990000, 990000, 1010000, 1009700
    )  # lower 97% of the city's height
    rows95 = evaluate_scenes([product("S", scene)], CITY, min_pct=95.0)
    rows100 = evaluate_scenes([product("S", scene)], CITY, min_pct=100.0)
    assert rows95[0]["status"] == "covered"
    assert rows100[0]["status"] == "not covered"


def test_a_footprint_covering_90_percent_fails_at_95() -> None:
    scene = lonlat_box(990000, 990000, 1020000, 1009000)
    assert (
        evaluate_scenes([product("S", scene)], CITY, min_pct=95.0)[0]["status"]
        == "not covered"
    )


def test_the_full_city_passes_at_100_by_the_exact_check() -> None:
    scene = lonlat_box(990000, 990000, 1020000, 1020000)
    row = evaluate_scenes([product("S", scene)], CITY, min_pct=100.0)[0]
    assert row["status"] == "covered" and row["edges_crossing"] == 0


def test_the_area_row_reports_the_measured_share_and_threshold() -> None:
    scene = lonlat_box(990000, 990000, 1010000, 1009700)
    row = evaluate_scenes([product("S", scene)], CITY, min_pct=95.0)[0]
    assert row["area_pct"] == pytest.approx(97.0, abs=0.5) and row["min_pct"] == 95.0


def test_a_bad_footprint_is_refused_at_any_threshold() -> None:
    bad = {"Name": "B", "Footprint": "POLYGON ((0 0, 1 0))"}
    assert evaluate_scenes([bad], CITY, min_pct=95.0)[0]["status"].startswith("refused")


def test_a_product_without_footprint_is_not_counted_as_covered() -> None:
    rows = evaluate_scenes([{"Name": "N"}], CITY, min_pct=95.0)
    assert "covered" not in summary(rows)


def test_the_default_is_the_exact_check() -> None:
    scene = lonlat_box(990000, 990000, 1010000, 1009700)
    assert evaluate_scenes([product("S", scene)], CITY)[0]["status"] == "not covered"


def test_exactly_the_threshold_passes(monkeypatch) -> None:
    # The boundary itself: a measured 95.0 at a 95% threshold is covered. Fixed measure, so it does not depend on the grid.
    import lots_twin.pipeline.footprint as fp

    monkeypatch.setattr(fp, "area_coverage_pct", lambda city, scene, grid_m: 95.0)
    scene = lonlat_box(990000, 990000, 1020000, 1020000)
    assert (
        evaluate_scenes([product("S", scene)], CITY, min_pct=95.0)[0]["status"]
        == "covered"
    )
    monkeypatch.setattr(fp, "area_coverage_pct", lambda city, scene, grid_m: 94.99)
    assert (
        evaluate_scenes([product("S", scene)], CITY, min_pct=95.0)[0]["status"]
        == "not covered"
    )
