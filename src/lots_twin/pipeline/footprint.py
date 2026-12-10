"""Footprints from the catalogue (WKT, longitude first) and the coverage of a municipality by each scene.

The catalogue writes the footprint as "geography'SRID=4326;POLYGON ((lon lat, ...))'". Its order is longitude,
latitude, the opposite of the metadata file (latitude, longitude). Both readings are tested so the swap cannot
pass silently. A footprint that is not a single closed ring is refused: nothing is repaired or guessed.
"""

import re
from typing import Any

from ..domain.errors import ContractError
from .coverage import Coverage, Ring, check_coverage
from .territory import Municipality

WRAPPER = re.compile(r"^\s*geography'SRID=4326;(.*)'\s*$", re.DOTALL)
POLYGON = re.compile(r"^\s*POLYGON\s*\(\((.*)\)\)\s*$", re.DOTALL | re.IGNORECASE)


def _position(pair: str) -> tuple[float, float]:
    parts = pair.split()
    if len(parts) != 2:
        raise ContractError(f"footprint position {pair.strip()!r} is not a longitude and a latitude")
    try:
        lon, lat = float(parts[0]), float(parts[1])
    except ValueError as exc:
        raise ContractError(f"footprint position {pair.strip()!r} is not numeric") from exc
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ContractError(f"footprint position ({lon}, {lat}) is not a valid longitude and latitude")
    return (lon, lat)


def _ring_body(text: str) -> str:
    inner = WRAPPER.match(text)
    poly = POLYGON.match(inner.group(1) if inner else text)
    if not poly or "(" in poly.group(1) or ")" in poly.group(1):
        raise ContractError("footprint is not a single POLYGON ring")
    return poly.group(1)


def parse_footprint(text: str) -> Ring:
    """A catalogue footprint as a closed ring of (longitude, latitude) pairs."""
    points = tuple(_position(pair) for pair in _ring_body(text).split(","))
    if len(points) < 4:
        raise ContractError("footprint needs at least four positions")
    if points[0] != points[-1]:
        raise ContractError("footprint ring is not closed")
    return points


def municipality_ring(m: Municipality) -> Ring:
    """The outer ring of a municipality that has one polygon and no holes. Anything else is refused."""
    if len(m.polygons) != 1 or len(m.polygons[0]) != 1:
        raise ContractError("the municipality must be one polygon without holes for this check")
    return m.polygons[0][0]


def evaluate_scenes(products: list[dict[str, Any]], municipality: Municipality) -> list[dict[str, Any]]:
    """One row per product: the coverage of the municipality by its footprint. Products without a footprint are
    reported as such, never counted as covered."""
    ring = municipality_ring(municipality)
    rows: list[dict[str, Any]] = []
    for p in products:
        name = str(p.get("Name", ""))
        if not p.get("Footprint"):
            rows.append({"name": name, "status": "no footprint"})
            continue
        try:
            cov: Coverage = check_coverage(ring, parse_footprint(str(p["Footprint"])))
        except ContractError as exc:
            rows.append({"name": name, "status": f"refused: {exc}"})
            continue
        rows.append(
            {
                "name": name,
                "status": "covered" if cov.covered else "not covered",
                "vertices_inside": cov.vertices_inside,
                "vertices_total": cov.vertices_total,
                "edges_crossing": cov.edges_crossing,
            }
        )
    return rows


def summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"].split(":")[0]] = counts.get(r["status"].split(":")[0], 0) + 1
    return {"products": len(rows), **counts}
