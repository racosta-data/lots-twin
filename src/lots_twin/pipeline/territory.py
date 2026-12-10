"""Read one municipality from the official DANE municipal layer (MGN2025, GeoJSON).

The code is matched exactly against the official field mpio_cdpmp (DIVIPOLA, five digits).
A geometry that is not valid is a contract error: the layer is refused, nothing is repaired or guessed.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..domain.errors import ContractError

DIVIPOLA = re.compile(r"^\d{5}$")
# Colombia's bounding box in CRS84 (longitude, latitude), generous on purpose
COLOMBIA = (-82.0, -4.5, -66.0, 14.0)


@dataclass(frozen=True)
class Municipality:
    code: str
    name: str
    department: str
    polygons: tuple[tuple[tuple[tuple[float, float], ...], ...], ...]  # polygons -> rings -> positions

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        xs = [x for poly in self.polygons for ring in poly for x, _ in ring]
        ys = [y for poly in self.polygons for ring in poly for _, y in ring]
        return (min(xs), min(ys), max(xs), max(ys))


def _position(pos: Any, where: str) -> tuple[float, float]:
    if not (isinstance(pos, list) and len(pos) >= 2 and all(isinstance(v, int | float) for v in pos[:2])):
        raise ContractError(f"{where}: every position must be two numbers")
    x, y = float(pos[0]), float(pos[1])
    if not (COLOMBIA[0] <= x <= COLOMBIA[2] and COLOMBIA[1] <= y <= COLOMBIA[3]):
        raise ContractError(f"{where}: position ({x}, {y}) is outside Colombia: wrong CRS or corrupt data")
    return (x, y)


def _ring(raw: Any, where: str) -> tuple[tuple[float, float], ...]:
    if not isinstance(raw, list) or len(raw) < 4:
        raise ContractError(f"{where}: a ring needs at least 4 positions")
    ring = tuple(_position(pos, where) for pos in raw)
    if ring[0] != ring[-1]:
        raise ContractError(f"{where}: the ring is not closed (first and last positions differ)")
    return ring


def _polygons(geometry: Any) -> tuple[tuple[tuple[tuple[float, float], ...], ...], ...]:
    if not isinstance(geometry, dict):
        raise ContractError("the feature has no geometry")
    kind, coords = geometry.get("type"), geometry.get("coordinates")
    if kind == "Polygon":
        coords = [coords]
    elif kind != "MultiPolygon":
        raise ContractError(f"geometry type {kind!r} is not a polygon")
    if not isinstance(coords, list) or not coords:
        raise ContractError("the geometry has no coordinates")
    polygons = []
    for p, poly in enumerate(coords):
        if not isinstance(poly, list) or not poly:
            raise ContractError(f"polygon {p} has no rings")
        polygons.append(tuple(_ring(r, f"polygon {p}, ring {i}") for i, r in enumerate(poly)))
    return tuple(polygons)


def _load(path: str | Path) -> dict[str, Any]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(f"{path} cannot be read as GeoJSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        raise ContractError("not a GeoJSON FeatureCollection")
    return doc


def _one_match(features: list[Any], code: str) -> dict[str, Any]:
    matches = [
        f
        for f in features
        if isinstance(f, dict) and isinstance(f.get("properties"), dict) and f["properties"].get("mpio_cdpmp") == code
    ]
    if len(matches) != 1:
        raise ContractError(f"expected exactly one municipality with mpio_cdpmp={code}, found {len(matches)}")
    return matches[0]


def read_municipality(path: str | Path, code: str) -> Municipality:
    """The municipality whose official code is `code`. Exactly one match is required."""
    if not DIVIPOLA.fullmatch(code):
        raise ContractError(f"{code!r} is not a five-digit DIVIPOLA code")
    feature = _one_match(_load(path)["features"], code)
    props = feature["properties"]
    return Municipality(
        code=code,
        name=str(props.get("mpio_cnmbr", "")),
        department=str(props.get("dpto_cnmbr", "")),
        polygons=_polygons(feature.get("geometry")),
    )
