"""Measure the buildings of the municipality from a local OpenStreetMap extract (decision 0013). Runs on your machine.

Prerequisite: the Colombia extract from Geofabrik (colombia-latest.osm.pbf) in data/osm/, and the `osmium` tool.
  sudo apt install osmium-tool
  mkdir -p data/osm && cd data/osm && wget https://download.geofabrik.de/south-america/colombia-latest.osm.pbf

Usage (repo root, venv active): python scripts/measure_buildings_local.py
Steps: write the municipality polygon, clip the extract to it, keep buildings only, export GeoJSON, measure. Writes
data/osm/buildings-measured.json. Nothing is downloaded by this script and nothing is versioned.
Attribution: © OpenStreetMap contributors, ODbL.
"""

import json
import shutil
import subprocess  # nosec B404: fixed osmium commands, no user input reaches them
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline.footprint import municipality_ring  # noqa: E402
from lots_twin.pipeline.osm_local import measure_lines, parse_ways  # noqa: E402
from lots_twin.pipeline.territory import read_municipality  # noqa: E402

LAYER = ROOT / "data/territories/MGN_ADM_MPIO_GRAFICO.geojson"
OSM = ROOT / "data/osm"
SOURCE = OSM / "colombia-latest.osm.pbf"
POLY = OSM / "municipality-08001.geojson"
CLIPPED = OSM / "barranquilla.osm.pbf"
BUILDINGS = OSM / "buildings.osm.pbf"
EXPORT = OSM / "buildings.geojsonseq"
REPORT = OSM / "buildings-measured.json"


def run(args: list[str]) -> None:
    print("running:", " ".join(args))
    subprocess.run(args, check=True)  # noqa: S603  # nosec B603: fixed arguments, no shell


def write_polygon() -> None:
    ring = municipality_ring(read_municipality(LAYER, "08001"))
    poly = {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in ring]]},
    }
    POLY.write_text(json.dumps(poly), encoding="utf-8")


def main() -> int:
    if shutil.which("osmium") is None:
        print("osmium is not installed. Install it with: sudo apt install osmium-tool")
        return 2
    if not SOURCE.exists():
        print(f"missing {SOURCE}. Download colombia-latest.osm.pbf from Geofabrik first.")
        return 2
    OSM.mkdir(parents=True, exist_ok=True)
    write_polygon()
    run(["osmium", "extract", "-p", str(POLY), str(SOURCE), "-o", str(CLIPPED), "--overwrite"])
    run(["osmium", "tags-filter", str(CLIPPED), "w/building", "-o", str(BUILDINGS), "--overwrite"])
    run(
        [
            "osmium",
            "export",
            str(BUILDINGS),
            "-f",
            "geojsonseq",
            "--add-unique-id=type_id",
            "-o",
            str(EXPORT),
            "--overwrite",
        ]
    )
    size = EXPORT.stat().st_size
    osmium_path = shutil.which("osmium")
    if osmium_path is None:
        raise SystemExit("osmium is not installed")
    info = subprocess.run(  # noqa: S603  # nosec B603: fixed arguments, no shell
        [osmium_path, "fileinfo", "-e", str(BUILDINGS)], check=True, capture_output=True, text=True
    )
    ways = parse_ways(info.stdout)
    with EXPORT.open(encoding="utf-8") as fh:
        report = measure_lines(fh, payload_bytes=size)
    report["building_ways"] = ways
    report["export_features"] = report.pop("buildings")
    report["attribution"] = "© OpenStreetMap contributors, ODbL"
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("written:", REPORT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
