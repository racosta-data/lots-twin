import json

from lots_twin.pipeline.osm_local import measure_export, measure_lines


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
