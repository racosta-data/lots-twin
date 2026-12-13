"""Export the publication for the static viewer. Run it on the maintainer's machine after publish_map.py.

Usage (repo root, venv active): python scripts/export_viewer.py
Reads data/publication/observed-min2.tif and manifest.json. Writes data/publication/viewer/publication.geojson and
manifest.json, to be copied next to viewer/index.html. Nothing is versioned.
"""

import json
import shutil
import sys
from pathlib import Path

import rasterio
from rasterio.transform import Affine

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline.export import mask_to_geojson  # noqa: E402

PUB = ROOT / "data/publication"
OUT = PUB / "viewer"


def main() -> int:
    with rasterio.open(PUB / "observed-min2.tif") as src:
        mask = src.read(1)
        transform: Affine = src.transform
        crs_epsg = src.crs.to_epsg()
    geojson = mask_to_geojson(mask, transform, crs_epsg)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "publication.geojson").write_text(json.dumps(geojson), encoding="utf-8")
    shutil.copy(PUB / "manifest.json", OUT / "manifest.json")
    print(f"observed polygons: {len(geojson['features'])}")
    print("written:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
