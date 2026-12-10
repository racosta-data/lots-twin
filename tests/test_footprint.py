import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.footprint import evaluate_scenes, municipality_ring, parse_footprint, summary
from lots_twin.pipeline.territory import Municipality

WKT = (
    "geography'SRID=4326;POLYGON ((-74.28745 11.75878, -75.00018 11.76004, -75.00018 10.76703, "
    "-74.51637 10.76625, -74.49609 10.76625, -74.28745 11.75878))'"
)
CITY = Municipality(
    "08001",
    "BARRANQUILLA",
    "ATLÁNTICO",
    (
        (
            (
                (-74.91914, 10.91392),
                (-74.75583, 10.91392),
                (-74.75583, 11.10537),
                (-74.91914, 11.10537),
                (-74.91914, 10.91392),
            ),
        ),
    ),
)


def test_the_catalogue_order_is_longitude_then_latitude() -> None:
    ring = parse_footprint(WKT)
    assert ring[0] == (-74.28745, 11.75878)  # longitude first, as the catalogue writes it
    assert all(-82 < lon < -70 for lon, _ in ring)


def test_the_geography_wrapper_is_optional() -> None:
    assert parse_footprint(WKT.split(";", 1)[1].rstrip("'")) == parse_footprint(WKT)


@pytest.mark.parametrize(
    "text",
    [
        "POLYGON ((0 0, 1 0, 1 1))",  # too few positions
        "POLYGON ((0 0, 1 0, 1 1, 0 1))",  # not closed
        "POINT (1 2)",  # not a polygon
        "POLYGON ((0 0, 1 0, 1 1, 0 0), (0.2 0.2, 0.3 0.2, 0.3 0.3, 0.2 0.2))",  # a hole
        "POLYGON ((0 0, x 0, 1 1, 0 0))",  # not numeric
        "POLYGON ((0 0, 1 2 3, 1 1, 0 0))",  # three values
        "POLYGON ((0 0, 200 0, 1 1, 0 0))",  # longitude out of range
        "",
    ],
)
def test_bad_footprints_are_refused(text: str) -> None:
    with pytest.raises(ContractError):
        parse_footprint(text)


def test_the_city_is_covered_by_a_footprint_that_contains_it() -> None:
    rows = evaluate_scenes([{"Name": "S2B_A", "Footprint": WKT}], CITY)
    assert rows[0]["status"] == "covered"


def test_a_footprint_that_misses_part_of_the_city_is_not_covered() -> None:
    small = "geography'SRID=4326;POLYGON ((-74.80 10.95, -74.70 10.95, -74.70 11.05, -74.80 11.05, -74.80 10.95))'"
    rows = evaluate_scenes([{"Name": "S2B_B", "Footprint": small}], CITY)
    assert rows[0]["status"] == "not covered"
    assert rows[0]["vertices_inside"] < rows[0]["vertices_total"]


def test_a_product_without_footprint_is_reported_not_counted_as_covered() -> None:
    rows = evaluate_scenes([{"Name": "S2B_C"}], CITY)
    assert rows[0]["status"] == "no footprint"
    assert "covered" not in summary(rows)


def test_a_bad_footprint_is_a_refusal_row_not_a_crash() -> None:
    rows = evaluate_scenes([{"Name": "S2B_D", "Footprint": "POLYGON ((0 0, 1 0))"}], CITY)
    assert rows[0]["status"].startswith("refused")


def test_a_municipality_with_holes_is_refused() -> None:
    holed = Municipality(
        "08001",
        "X",
        "Y",
        (
            (
                ((-74.9, 10.9), (-74.8, 10.9), (-74.8, 11.0), (-74.9, 10.9)),
                ((-74.88, 10.92), (-74.85, 10.92), (-74.85, 10.95), (-74.88, 10.92)),
            ),
        ),
    )
    with pytest.raises(ContractError, match="holes"):
        municipality_ring(holed)


def test_the_summary_counts_each_status() -> None:
    rows = [{"status": "covered"}, {"status": "covered"}, {"status": "not covered"}, {"status": "refused: x"}]
    assert summary(rows) == {"products": 4, "covered": 2, "not covered": 1, "refused": 1}
