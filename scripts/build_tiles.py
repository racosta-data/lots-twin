"""Build the PMTiles of the twin: buildings (2D for all, `measured` marks the 3D ones) and the observed mask.

Run on the maintainer's machine. Needs two tools on PATH: tippecanoe and pmtiles (go-pmtiles).
Inputs: data/osm/buildings.geojsonseq (decision 0013) and data/publication/viewer/publication.geojson (decision 0011).
Outputs under data/tiles/ (not versioned): buildings.pmtiles, observed.pmtiles, tiles-manifest.json (schema v1).
"""

import json
import shutil
import subprocess  # nosec B404: fixed tool calls, no shell
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline.osm_local import tag_measured  # noqa: E402

BUILDINGS_IN = ROOT / "data/osm/buildings.geojsonseq"
MASK_IN = ROOT / "data/publication/viewer/publication.geojson"
OUT = ROOT / "data/tiles"
TAGGED = OUT / "buildings-tagged.geojsonseq"
MANIFEST = OUT / "tiles-manifest.json"
SCHEMA = "lots-twin/tiles/v1"


def tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise SystemExit(f"{name} is not installed; see the setup notes before running this script")
    return path


def run(args: list[str]) -> None:
    print("running:", " ".join(args))
    subprocess.run(args, check=True)  # noqa: S603  # nosec B603: fixed arguments, no shell


def tag_buildings() -> tuple[int, int]:
    total = measured = 0
    with BUILDINGS_IN.open(encoding="utf-8") as src, TAGGED.open("w", encoding="utf-8") as dst:
        for line in src:
            out = tag_measured(line)
            if out is None:
                continue
            total += 1
            measured += '"measured":true' in out
            dst.write(out + "\n")
    return total, measured


def build(tippecanoe: str, pmtiles: str, source: Path, layer: str, minzoom: int, maxzoom: int) -> Path:
    mb = OUT / f"{layer}.mbtiles"
    pm = OUT / f"{layer}.pmtiles"
    run(
        [
            tippecanoe,
            "-o",
            str(mb),
            "-l",
            layer,
            "-Z",
            str(minzoom),
            "-z",
            str(maxzoom),
            "--drop-densest-as-needed",
            "--force",
            str(source),
        ]
    )
    run([pmtiles, "convert", str(mb), str(pm)])
    mb.unlink(missing_ok=True)
    return pm


def main() -> int:
    tippecanoe = tool("tippecanoe")
    pmtiles = tool("pmtiles")
    OUT.mkdir(parents=True, exist_ok=True)
    total, measured = tag_buildings()
    print(f"buildings: {total} features, {measured} with a measured height or level count")
    buildings = build(tippecanoe, pmtiles, TAGGED, "buildings", 13, 17)
    observed = build(tippecanoe, pmtiles, MASK_IN, "observed", 4, 16)
    manifest = {
        "schema": SCHEMA,
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "layers": {
            "buildings": {"file": buildings.name, "features": total, "measured": measured, "zoom": [13, 17]},
            "observed": {"file": observed.name, "zoom": [4, 16]},
        },
        "attribution": "© OpenStreetMap contributors, ODbL",
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    TAGGED.unlink(missing_ok=True)
    print("written:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
