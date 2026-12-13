"""Per-pixel observation pass over the validated scenes (decision 0011). Run it on the maintainer's machine.

Usage (repo root, venv active): python scripts/pixel_pass.py
Reads data/phase1/zones-current.json (validated scenes) and the fixed window. Downloads one validated scene at a time,
checks its MD5, reads its SCL mask inside Barranquilla, and keeps the count per pixel. Everything under data/pixels/
is local and is not versioned. Resumable: scenes already counted are not read again.

Stops before any download if a validated scene is not in the catalogue search. Stops if a scene is not on the grid
of the run. A scene whose MD5 does not match is skipped and reported, never counted.
"""

import getpass
import json
import os
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import transform_geom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.domain.errors import ContractError  # noqa: E402
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.coverage import Ring  # noqa: E402
from lots_twin.pipeline.footprint import municipality_ring  # noqa: E402
from lots_twin.pipeline.pixels import (  # noqa: E402
    ObservationCounter,
    exactly_one,
    load_checkpoint,
    observed_mask,
    same_grid,
    save_checkpoint,
    write_counts,
)
from lots_twin.pipeline.territory import read_municipality  # noqa: E402

LAYER = ROOT / "data/territories/MGN_ADM_MPIO_GRAFICO.geojson"
ZONES = ROOT / "data/phase1/zones-current.json"
WINDOW = ROOT / "data/phase1/window.json"
PIX = ROOT / "data/pixels"
CHECKPOINT = PIX / "checkpoint.npz"
GRID = PIX / "grid.json"
TIF = PIX / "observations.tif"
REPORT = PIX / "report.json"
SCRATCH = ROOT / "data/raw/pixels"
SCL = "IMG_DATA/R20m/"


def validated_names() -> list[str]:
    zones: dict[str, Any] = json.loads(ZONES.read_text(encoding="utf-8"))
    return sorted(name for name, rec in zones.items() if rec.get("zone") == "validated")


def catalogue(window: dict[str, str]) -> dict[str, dict[str, Any]]:
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, window["start"], window["end"], 100)
    products, _ = cdse.search_all(url, None)
    return {p["Name"]: p for p in products if p.get("Id")}


def scl_path_in(zip_path: Path, work: Path) -> Path:
    with zipfile.ZipFile(zip_path) as archive:
        member = next(n for n in archive.namelist() if SCL in n and n.endswith("_SCL_20m.jp2"))
        target = work / Path(member).name
        target.write_bytes(archive.read(member))
    return target


def city_mask_for(ring: Ring, shape: tuple[int, int], transform: Affine, crs_epsg: int) -> np.ndarray:
    geom = transform_geom(
        "EPSG:4326", CRS.from_epsg(crs_epsg), {"type": "Polygon", "coordinates": [[list(p) for p in ring]]}
    )
    mask: np.ndarray = geometry_mask([geom], out_shape=shape, transform=transform, invert=True)
    return mask


def read_scene(name: str, product: dict[str, Any], session: cdse.LoginSession) -> tuple[np.ndarray, Affine, int] | None:
    """Download one validated scene, check its MD5 and return its SCL raster, its transform and its CRS.
    None if the MD5 does not match: the scene is then skipped, never counted."""
    zip_path = SCRATCH / f"{name}.zip"
    work = SCRATCH / f"{name}.d"
    work.mkdir(parents=True, exist_ok=True)
    try:
        got = cdse.download_with_md5(product["Id"], session.token(), zip_path)
        if got["md5"] != cdse.md5_from_product(product):
            return None
        with rasterio.open(scl_path_in(zip_path, work)) as src:
            return src.read(1), src.transform, src.crs.to_epsg()
    finally:
        zip_path.unlink(missing_ok=True)
        for leftover in work.glob("*"):
            leftover.unlink(missing_ok=True)
        if work.exists():
            work.rmdir()


def define_grid(data: np.ndarray, transform: Affine, crs_epsg: int, ring: Ring) -> tuple[dict[str, Any], np.ndarray]:
    """The grid of this run, recorded once in grid.json. Returns the grid and the city mask on it."""
    grid = {
        "shape": [data.shape[0], data.shape[1]],
        "transform": [round(v, 9) for v in list(transform)[:6]],
        "crs": crs_epsg,
    }
    PIX.mkdir(parents=True, exist_ok=True)
    GRID.write_text(json.dumps(grid, indent=2), encoding="utf-8")
    return grid, city_mask_for(ring, (data.shape[0], data.shape[1]), transform, crs_epsg)


def main() -> int:
    names = validated_names()
    products = catalogue(json.loads(WINDOW.read_text(encoding="utf-8")))
    missing = [n for n in names if n not in products]
    if missing:
        print(f"{len(missing)} validated scenes are not in the catalogue for this window. Nothing was downloaded:")
        for n in missing:
            print("  ", n)
        return 2
    ring = municipality_ring(read_municipality(LAYER, "08001"))
    grid = json.loads(GRID.read_text(encoding="utf-8")) if GRID.exists() else None
    city_mask: np.ndarray | None = None
    counter: ObservationCounter | None = None
    if grid is not None:
        transform = Affine(*grid["transform"])
        city_mask = city_mask_for(ring, (grid["shape"][0], grid["shape"][1]), transform, grid["crs"])
        counter = load_checkpoint(CHECKPOINT, (grid["shape"][0], grid["shape"][1]))
    session = cdse.LoginSession()
    user = os.environ.get("CDSE_USERNAME") or input("Correo de Copernicus: ")
    session.login(user, cdse.strip_paste_markers(getpass.getpass("Contrasena (oculta): ")))
    skipped: dict[str, str] = {}
    for name in names:
        if counter is not None and name in counter.scenes:
            continue
        scene = read_scene(name, products[name], session)
        if scene is None:
            skipped[name] = "md5 mismatch"
            print("skipped (md5 mismatch):", name)
            continue
        data, transform_now, crs_now = scene
        if grid is None:
            grid, city_mask = define_grid(data, transform_now, crs_now, ring)
            counter = load_checkpoint(CHECKPOINT, (grid["shape"][0], grid["shape"][1]))
        if counter is None or city_mask is None:
            raise ContractError("internal: the run grid is not defined")
        if not same_grid(grid, transform_now, (data.shape[0], data.shape[1]), crs_now):
            raise ContractError(f"{name} is not on the grid of this run")
        counter.add(name, observed_mask(data, city_mask))
        save_checkpoint(CHECKPOINT, counter)
        print("counted:", name)
    if counter is None or city_mask is None or grid is None:
        print("no scene was counted")
        return 1
    write_counts(TIF, counter.counts, Affine(*grid["transform"]), CRS.from_epsg(grid["crs"]))
    report = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "scenes_counted": len(counter.scenes),
        "scenes_skipped": skipped,
        "pixels_inside_city": int(city_mask.sum()),
        "observed_by_at_least_one": int(((counter.counts >= 1) & city_mask).sum()),
        "observed_by_at_least_two": int(((counter.counts >= 2) & city_mask).sum()),
        "observed_by_exactly_one": exactly_one(counter.counts, city_mask),
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("counts written to", TIF)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
