import json

import pytest

from lots_twin.pipeline.osm_local import (
    count_measured,
    inventory_heights,
    is_measured_3d,
    measure_export,
    measure_lines,
    parse_height_m,
    parse_ways,
    tag_measured,
)


def square(x: float, y: float) -> dict:
    return {"type": "Polygon", "coordinates": [[[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]]]}


def feature(props: dict, geom: dict | None = None) -> dict:
    return {"type": "Feature", "properties": props, "geometry": geom or square(0, 0)}


def test_counts_and_vertices_of_buildings() -> None:
    col = {
        "features": [
            feature({"building": "yes", "height": "9"}),
            feature({"building": "yes"}),
            feature({"highway": "primary"}, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}),
        ]
    }
    out = measure_export(col, payload_bytes=1024 * 1024)
    assert out["buildings"] == 2 and out["with_height"] == 1
    assert out["polygons"] == 2 and out["vertices"] == 10
    assert out["export_megabytes"] == 1.0


def test_a_multipolygon_counts_all_its_rings() -> None:
    geom = {
        "type": "MultiPolygon",
        "coordinates": [[[[0, 0], [1, 0], [0, 1], [0, 0]]], [[[5, 5], [6, 5], [5, 6], [5, 5]]]],
    }
    out = measure_export({"features": [feature({"building": "yes"}, geom)]}, 0)
    assert out["vertices"] == 8


def test_levels_alone_count_as_real_heights() -> None:
    col = {"features": [feature({"building": "yes", "building:levels": "4"})]}
    assert measure_export(col, 0)["with_height_or_levels"] == 1


def test_an_empty_export_is_zero() -> None:
    out = measure_export({"features": []}, 0)
    assert out["buildings"] == 0 and out["use_real_heights"] is False


def test_streamed_lines_give_the_same_result_as_the_collection() -> None:
    feats = [
        feature({"building": "yes", "height": "9"}),
        feature({"building": "yes"}),
        feature({"building": "yes", "building:levels": "2"}),
    ]
    lines = [json.dumps(f) for f in feats]
    streamed = measure_lines(lines, 1024)
    whole = measure_export({"features": feats}, 1024)
    assert streamed == whole


def test_the_geojson_sequence_record_separator_is_handled() -> None:
    lines = ["\x1e" + json.dumps(feature({"building": "yes"})) + "\n", "\n"]
    assert measure_lines(lines, 0)["buildings"] == 1


FILEINFO = """File:
  Format: PBF
  Number of nodes: 1065849
  Number of ways: 249618
  Number of relations: 0
"""


def test_the_building_ways_are_read_from_fileinfo() -> None:
    assert parse_ways(FILEINFO) == 249618


def test_missing_ways_line_is_an_error_not_zero() -> None:
    with pytest.raises(ValueError):
        parse_ways("File:\n  Number of nodes: 5\n")


def test_a_measured_height_or_level_count_is_marked() -> None:
    h = json.loads(tag_measured(json.dumps(feature({"building": "yes", "height": "9"}))))
    levels = json.loads(tag_measured(json.dumps(feature({"building": "yes", "building:levels": "3"}))))
    n = json.loads(tag_measured(json.dumps(feature({"building": "yes"}))))
    assert h["properties"]["measured"] is True
    assert levels["properties"]["measured"] is True
    assert n["properties"]["measured"] is False


def test_blank_lines_are_skipped_and_the_separator_is_handled() -> None:
    assert tag_measured("   \n") is None
    line = "\x1e" + json.dumps(feature({"building": "yes"})) + "\n"
    assert json.loads(tag_measured(line))["properties"]["measured"] is False


def test_count_reads_the_parsed_flag_not_the_text() -> None:
    lines = [
        tag_measured(json.dumps(feature({"building": "yes", "height": "9"}))),
        tag_measured(json.dumps(feature({"building": "yes", "building:levels": "3"}))),
        tag_measured(json.dumps(feature({"building": "yes"}))),
        "   ",
    ]
    assert count_measured([line for line in lines if line is not None]) == (3, 2)


@pytest.mark.parametrize(
    "raw, metres", [("9", 9.0), ("9.5 m", 9.5), ("12,5 m", 12.5), ("12 metros", 12.0), ("12m", 12.0)]
)
def test_plain_metre_heights_are_parsed(raw: str, metres: float) -> None:
    assert parse_height_m(raw) == metres


@pytest.mark.parametrize("raw", ["12 ft", "tall", "0", "-3", "10-12", "", "9 m 5 cm"])
def test_anything_else_is_not_a_measured_height(raw: str) -> None:
    assert parse_height_m(raw) is None


def test_inventory_counts_without_assigning_heights() -> None:
    lines = [
        json.dumps(feature({"building": "yes", "height": "9"})),
        json.dumps(feature({"building": "yes", "height": "12 ft"})),
        json.dumps(feature({"building": "yes", "building:levels": "4"})),
        json.dumps(feature({"highway": "primary"})),
    ]
    out = inventory_heights(lines)
    assert out["buildings"] == 3
    assert out["explicit_height_tag"] == 2 and out["explicit_height_parsed_m"] == 1
    assert out["levels_only_not_converted"] == 1
    assert out["unparsed_height_samples"] == [("12 ft", 1)]


def test_inventory_counts_each_building_once_as_a_polygon() -> None:
    poly = {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {"building": "yes", "height": "9"},
    }
    outline = {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": []},
        "properties": {"building": "yes", "height": "9"},
    }
    entrance = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [0, 0]},
        "properties": {"building": "yes", "height": "9"},
    }
    out = inventory_heights([json.dumps(poly), json.dumps(outline), json.dumps(entrance)])
    assert out["buildings"] == 1
    assert out["explicit_height_tag"] == 1


def test_a_plain_metre_height_is_exported_as_a_number() -> None:
    out = json.loads(tag_measured(json.dumps(feature({"building": "yes", "height": "9.5 m"}))))
    assert out["properties"]["height_m"] == 9.5


def test_levels_and_unreadable_heights_get_no_height_m() -> None:
    levels = json.loads(tag_measured(json.dumps(feature({"building": "yes", "building:levels": "4"}))))
    tall = json.loads(tag_measured(json.dumps(feature({"building": "yes", "height": "12 ft"}))))
    assert "height_m" not in levels["properties"]
    assert "height_m" not in tall["properties"]


def test_outlines_and_points_are_not_kept_as_buildings() -> None:
    outline = {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": []},
        "properties": {"building": "yes"},
    }
    entrance = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {}}
    assert tag_measured(json.dumps(outline)) is None
    assert tag_measured(json.dumps(entrance)) is None


def test_the_osm_id_is_the_way_number_so_a_building_counts_once() -> None:
    poly = {
        "type": "Feature",
        "id": "a123456",
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {"building": "yes"},
    }
    out = json.loads(tag_measured(json.dumps(poly)))
    assert out["properties"]["osm_id"] == 123456


def test_only_buildings_with_a_height_m_are_selected_for_3d() -> None:
    with_height = json.dumps(feature({"building": "yes", "height": "9", "measured": True, "height_m": 9.0}))
    levels = json.dumps(feature({"building": "yes", "building:levels": "4", "measured": True}))
    plain = json.dumps(feature({"building": "yes"}))
    assert is_measured_3d(with_height) is True
    assert is_measured_3d(levels) is False
    assert is_measured_3d(plain) is False
    assert is_measured_3d("   ") is False
