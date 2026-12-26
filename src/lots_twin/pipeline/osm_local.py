"""Measure buildings from a local OpenStreetMap export (decision 0013).

Input: a GeoJSON exported with `osmium export` from buildings already clipped to the municipality. Each feature carries
its OSM tags as properties. The rules here are pure and tested offline.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

# Above this share of buildings with a real height or level count, the 3D layer uses real heights (decision 0013).
REAL_HEIGHT_THRESHOLD = 0.8


def _vertices(geometry: dict[str, Any]) -> int:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if kind == "Polygon":
        return sum(len(ring) for ring in coords)
    if kind == "MultiPolygon":
        return sum(len(ring) for poly in coords for ring in poly)
    return 0


def measure_export(collection: dict[str, Any], payload_bytes: int) -> dict[str, Any]:
    """Counts, real-height coverage and geometry weight of a clipped building export."""
    buildings = 0
    with_height = 0
    with_levels = 0
    with_either = 0
    polygons = 0
    vertices = 0
    for feature in collection.get("features", []):
        props = feature.get("properties") or {}
        if "building" not in props:
            continue
        buildings += 1
        has_h = "height" in props
        has_l = "building:levels" in props
        with_height += has_h
        with_levels += has_l
        with_either += has_h or has_l
        geom = feature.get("geometry") or {}
        polygons += 1 if geom.get("type") in ("Polygon", "MultiPolygon") else 0
        vertices += _vertices(geom)
    share = with_either / buildings if buildings else 0.0
    return {
        "buildings": buildings,
        "with_height": with_height,
        "with_levels": with_levels,
        "with_height_or_levels": with_either,
        "share_with_real_height": round(share, 4),
        "use_real_heights": share >= REAL_HEIGHT_THRESHOLD,
        "polygons": polygons,
        "vertices": vertices,
        "export_megabytes": round(payload_bytes / 1_048_576, 2),
    }


def measure_lines(lines: Iterable[str], payload_bytes: int) -> dict[str, Any]:
    """The same rules as measure_export, read from a GeoJSON sequence (RFC 8142): one feature per line.

    Each line is parsed and dropped, so memory stays flat however many buildings the file holds.
    """
    features = (json.loads(line.strip().lstrip("\x1e")) for line in lines if line.strip().lstrip("\x1e"))
    return measure_export({"features": features}, payload_bytes)


def parse_ways(fileinfo_text: str) -> int:
    """The number of OSM ways in the output of `osmium fileinfo -e`. Ways are the buildings: one way is one building.

    Raises if the line is missing, so a changed tool output is never read as zero buildings.
    """
    match = re.search(r"Number of ways:\s*(\d+)", fileinfo_text)
    if match is None:
        raise ValueError("osmium fileinfo output has no 'Number of ways' line")
    return int(match.group(1))


def tag_measured(line: str) -> str | None:
    """One GeoJSON-seq line with a boolean `measured` property: true only where a height or level count is in OSM.

    Returns None for a blank line and for anything that is not a building polygon.
    """
    body = line.strip().lstrip("\x1e")
    if not body:
        return None
    feature = json.loads(body)
    geometry = feature.get("geometry") or {}
    # Only the polygon is kept: the outline (LineString) is the same building and would be counted twice.
    if geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return None
    props = feature.get("properties") or {}
    props["measured"] = ("height" in props) or ("building:levels" in props)
    # Stable OSM id (the number of the way, from `osmium export --add-unique-id=type_id`): counts a building once.
    raw_id = str(feature.get("id") or "")
    digits = raw_id.lstrip("waer")
    if digits.isdigit():
        props["osm_id"] = int(digits)
    # Decision 0016: the 3D layer reads this numeric value only, and only when the height is a plain metre value.
    height_m = parse_height_m(str(props["height"])) if "height" in props else None
    if height_m is not None:
        props["height_m"] = height_m
    feature["properties"] = props
    return json.dumps(feature, ensure_ascii=False)


def count_measured(tagged: Iterable[str]) -> tuple[int, int]:
    """(features, measured) of tagged GeoJSON-seq lines. Reads the parsed `measured` flag, never the text."""
    total = 0
    measured = 0
    for line in tagged:
        if not line.strip():
            continue
        props = json.loads(line)["properties"]
        total += 1
        measured += props.get("measured") is True
    return total, measured


_HEIGHT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(m|mt|mts|metros?|meters?|metres?)?\s*$", re.IGNORECASE)


def parse_height_m(raw: str) -> float | None:
    """A height in metres from an OSM `height` value, or None if it is not a plain positive metre value.

    Accepts "9", "9.5 m", "12,5 m", "12 metros". Anything else (feet, words, ranges, negatives, zero) is None,
    so it is never drawn as measured (decision 0013).
    """
    match = _HEIGHT.match(raw)
    if match is None:
        return None
    value = float(match.group(1).replace(",", "."))
    return value if value > 0 else None


def inventory_heights(tagged_or_raw: Iterable[str]) -> dict[str, Any]:
    """Counts of how buildings carry height information. Read-only: it reports, it never assigns heights."""
    buildings = 0
    explicit = 0
    parsed = 0
    levels_only = 0
    unparsed_samples: Counter[str] = Counter()
    for line in tagged_or_raw:
        body = line.strip().lstrip("\x1e")
        if not body:
            continue
        feature = json.loads(body)
        geometry = feature.get("geometry") or {}
        # Osmium exports each building as a LineString (its outline) and as a (Multi)Polygon: count only polygons,
        # so one building is counted once. Points are entrances and other nodes, never buildings.
        if geometry.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        props = feature.get("properties") or {}
        if "building" not in props:
            continue
        buildings += 1
        if "height" in props:
            explicit += 1
            value = parse_height_m(str(props["height"]))
            if value is None:
                unparsed_samples[str(props["height"])[:40]] += 1
            else:
                parsed += 1
        elif "building:levels" in props:
            levels_only += 1
    return {
        "buildings": buildings,
        "explicit_height_tag": explicit,
        "explicit_height_parsed_m": parsed,
        "levels_only_not_converted": levels_only,
        "unparsed_height_samples": unparsed_samples.most_common(15),
    }


def is_measured_3d(line: str) -> bool:
    """True when a tagged GeoJSON-seq line is a building with a plain metre height (decision 0016)."""
    body = line.strip().lstrip("\x1e")
    if not body:
        return False
    props = json.loads(body).get("properties") or {}
    return "height_m" in props
