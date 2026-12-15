import json

import pytest

from lots_twin.pipeline.osm_local import measure_export, measure_lines, parse_ways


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
