"""Build the publication of Barranquilla (decisions 0010 and 0011). Run it on the maintainer's machine.

Usage (repo root, venv active):
    python scripts/publish_map.py --zones data/phase1/zones-current.json

--zones is required and must be zones-current.json. facts.json is refused. Reads the per-pixel counts from
data/pixels/observations.tif and the grid from data/pixels/grid.json. Writes data/publication/ (not versioned):
observed-min2.tif (1 observed, 0 not) and manifest.json (provenance).
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import transform_geom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rasterio.crs import CRS  # noqa: E402

from lots_twin.pipeline.footprint import municipality_ring  # noqa: E402
from lots_twin.pipeline.pixels import MIN_OBSERVATIONS  # noqa: E402
from lots_twin.pipeline.publication import (  # noqa: E402
    build_manifest,
    check_zones_path,
    observed_mask,
    write_mask,
)
from lots_twin.pipeline.territory import read_municipality  # noqa: E402

LAYER = ROOT / "data/territories/MGN_ADM_MPIO_GRAFICO.geojson"
GRID = ROOT / "data/pixels/grid.json"
COUNTS = ROOT / "data/pixels/observations.tif"
WINDOW = ROOT / "data/phase1/window.json"
OUT = ROOT / "data/publication"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zones", required=True, help="the current zones file: zones-current.json")
    args = parser.parse_args()
    zones_path = Path(args.zones)
    check_zones_path(zones_path)
    zones: dict[str, Any] = json.loads(zones_path.read_text(encoding="utf-8"))
    grid = json.loads(GRID.read_text(encoding="utf-8"))
    transform = Affine(*grid["transform"])
    shape = (grid["shape"][0], grid["shape"][1])
    ring = municipality_ring(read_municipality(LAYER, "08001"))
    geom = transform_geom(
        "EPSG:4326", CRS.from_epsg(grid["crs"]), {"type": "Polygon", "coordinates": [[list(p) for p in ring]]}
    )
    city: np.ndarray = geometry_mask([geom], out_shape=shape, transform=transform, invert=True)
    with rasterio.open(COUNTS) as src:
        counts = src.read(1)
    mask = observed_mask(counts, city, MIN_OBSERVATIONS)
    window = json.loads(WINDOW.read_text(encoding="utf-8"))
    manifest = build_manifest(
        zones, window, city_pixels=int(city.sum()), observed_pixels=int(mask.sum()), minimum=MIN_OBSERVATIONS
    )
    manifest["generated"] = datetime.now(UTC).isoformat(timespec="seconds")
    write_mask(OUT / "observed-min2.tif", mask, transform, grid["crs"])
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in (
                    "validated_scenes",
                    "city_pixels",
                    "observed_pixels",
                    "unobserved_pixels",
                    "minimum_observations",
                )
            },
            indent=2,
        )
    )
    print("written:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
