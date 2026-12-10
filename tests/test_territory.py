import json
from pathlib import Path

import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.territory import read_municipality

SQUARE = [[-74.9, 10.9], [-74.8, 10.9], [-74.8, 11.0], [-74.9, 11.0], [-74.9, 10.9]]


def layer(tmp_path: Path, features: list, name: str = "layer.geojson") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return path


_DEFAULT = object()


def feature(code: str, geometry: object = _DEFAULT, name: str = "BARRANQUILLA") -> dict:
    """A layer feature. geometry=None means the feature has no geometry member at all."""
    item: dict = {"type": "Feature", "properties": {"mpio_cdpmp": code, "mpio_cnmbr": name, "dpto_cnmbr": "ATLÁNTICO"}}
    if geometry is _DEFAULT:
        item["geometry"] = {"type": "Polygon", "coordinates": [SQUARE]}
    elif geometry is not None:
        item["geometry"] = geometry
    return item


def test_the_official_code_selects_exactly_one_municipality(tmp_path: Path) -> None:
    path = layer(
        tmp_path, [feature("08001"), feature("05001", {"type": "Polygon", "coordinates": [SQUARE]}, "MEDELLÍN")]
    )
    m = read_municipality(path, "08001")
    assert (m.code, m.name, m.department) == ("08001", "BARRANQUILLA", "ATLÁNTICO")
    assert m.bbox == (-74.9, 10.9, -74.8, 11.0)


def test_a_multipolygon_is_read_as_several_polygons(tmp_path: Path) -> None:
    other = [[-74.7, 10.9], [-74.6, 10.9], [-74.6, 11.0], [-74.7, 11.0], [-74.7, 10.9]]
    geometry = {"type": "MultiPolygon", "coordinates": [[SQUARE], [other]]}
    m = read_municipality(layer(tmp_path, [feature("08001", geometry)]), "08001")
    assert len(m.polygons) == 2


def test_a_code_with_no_match_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="found 0"):
        read_municipality(layer(tmp_path, [feature("05001")]), "08001")


def test_two_matches_are_refused_not_chosen_between(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="found 2"):
        read_municipality(layer(tmp_path, [feature("08001"), feature("08001", name="DUPLICADO")]), "08001")


@pytest.mark.parametrize("code", ["8001", "080011", "08A01", "", "08001 "])
def test_a_malformed_code_is_refused(tmp_path: Path, code: str) -> None:
    with pytest.raises(ContractError, match="DIVIPOLA"):
        read_municipality(layer(tmp_path, [feature("08001")]), code)


def test_an_open_ring_is_refused(tmp_path: Path) -> None:
    open_ring = SQUARE[:-1]
    with pytest.raises(ContractError, match="not closed"):
        read_municipality(layer(tmp_path, [feature("08001", {"type": "Polygon", "coordinates": [open_ring]})]), "08001")


def test_a_ring_with_too_few_positions_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="at least 4"):
        read_municipality(
            layer(tmp_path, [feature("08001", {"type": "Polygon", "coordinates": [SQUARE[:3]]})]), "08001"
        )


def test_coordinates_outside_colombia_are_refused(tmp_path: Path) -> None:
    far = [[500000.0, 1100000.0], [500100.0, 1100000.0], [500100.0, 1100100.0], [500000.0, 1100000.0]]
    with pytest.raises(ContractError, match="outside Colombia"):
        read_municipality(layer(tmp_path, [feature("08001", {"type": "Polygon", "coordinates": [far]})]), "08001")


@pytest.mark.parametrize(
    "geometry", [{"type": "Point", "coordinates": [-74.9, 10.9]}, None, {"type": "Polygon", "coordinates": []}]
)
def test_a_geometry_that_is_not_a_polygon_is_refused(tmp_path: Path, geometry: dict | None) -> None:
    with pytest.raises(ContractError):
        read_municipality(layer(tmp_path, [feature("08001", geometry)]), "08001")


def test_a_file_that_is_not_geojson_is_refused(tmp_path: Path) -> None:
    bad = tmp_path / "bad.geojson"
    bad.write_text("not json", encoding="utf-8")
    with pytest.raises(ContractError, match="cannot be read"):
        read_municipality(bad, "08001")
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"type": "Feature"}), encoding="utf-8")
    with pytest.raises(ContractError, match="FeatureCollection"):
        read_municipality(other, "08001")
