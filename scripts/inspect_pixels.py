"""Read-only: what one scene says at given lon/lat points (for pixels with no observation).

Usage (repo root, venv active):
    python scripts/inspect_pixels.py                 # downloads ONE validated scene, reads the two gap pixels
    python scripts/inspect_pixels.py --zip PATH.zip  # uses a scene you already have
Reads the SCL class and the B02, B03, B04 values (10 m) at each point. Changes nothing under git.
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import rasterio
from rasterio.warp import transform as warp_transform

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

GAPS = ROOT / "data/pixels/gaps.geojson"
ZONES = ROOT / "data/phase1/zones-current.json"
SCRATCH = ROOT / "data/raw/inspect"
SCL_NAMES = {
    0: "no data",
    1: "saturated",
    2: "dark area",
    3: "cloud shadow",
    4: "vegetation",
    5: "bare soil",
    6: "water",
    7: "unclassified",
    8: "cloud medium",
    9: "cloud high",
    10: "thin cirrus",
    11: "snow",
}


def sample(path: Path, lon: float, lat: float) -> int | None:
    """Value of the raster at a lon/lat point, or None if the point is outside it."""
    with rasterio.open(path) as src:
        x, y = warp_transform("EPSG:4326", src.crs, [lon], [lat])
        row, col = src.index(x[0], y[0])
        if not (0 <= row < src.height and 0 <= col < src.width):
            return None
        return int(src.read(1, window=((row, row + 1), (col, col + 1)))[0, 0])


def points() -> list[tuple[float, float]]:
    data: dict[str, Any] = json.loads(GAPS.read_text(encoding="utf-8"))
    return [tuple(f["geometry"]["coordinates"]) for f in data["features"] if f["properties"]["class"] == "zero"]


def read_zip(zip_path: Path) -> dict[str, Path]:
    work = SCRATCH / zip_path.stem
    work.mkdir(parents=True, exist_ok=True)
    wanted = {
        "SCL": r"IMG_DATA/R20m/.*_SCL_20m\.jp2$",
        "B02": r"_B02_10m\.jp2$",
        "B03": r"_B03_10m\.jp2$",
        "B04": r"_B04_10m\.jp2$",
    }
    out: dict[str, Path] = {}
    with zipfile.ZipFile(zip_path) as archive:
        for key, pattern in wanted.items():
            member = next(n for n in archive.namelist() if re.search(pattern, n))
            target = work / Path(member).name
            target.write_bytes(archive.read(member))
            out[key] = target
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip")
    args = parser.parse_args()
    if args.zip:
        files = read_zip(Path(args.zip))
        name = Path(args.zip).stem
    else:
        zones: dict[str, Any] = json.loads(ZONES.read_text(encoding="utf-8"))
        name = sorted(k for k, v in zones.items() if v.get("zone") == "validated")[0]
        print("no --zip given: the first validated scene is", name)
        print("download it first with the same login as pixel_pass.py, then pass --zip")
        return 2
    for lon, lat in points():
        scl = sample(files["SCL"], lon, lat)
        label = SCL_NAMES.get(scl, "?") if scl is not None else "outside the raster"
        rgb = [sample(files[b], lon, lat) for b in ("B04", "B03", "B02")]
        print(f"{lon:.6f} {lat:.6f}  SCL {scl} ({label})  B04 {rgb[0]} B03 {rgb[1]} B02 {rgb[2]}")
    print("scene:", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
