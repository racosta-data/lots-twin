"""Phase 1: run the maze on every covering scene of Barranquilla, from the real products.

Usage (repo root, venv active): python scripts/phase1_maze.py
Asks for the Copernicus login once (hidden password). Downloads one product at a time, checks its MD5, measures its
facts, deletes the zip, and records the result. Resumable: scenes already recorded are not read again.

Writes: data/phase1/facts.json (measurements only: one record per scene, with the SCL class histogram used for the
class review) and one write-once Parquet run file under data/runs/ (the maze rows of this run).
It never writes a zone: zones come only from scripts/recalc_zones.py (decision 0010).
"""

import getpass
import json
import os
import re
import sys
import uuid
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import rasterio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.catalog import load_catalog  # noqa: E402
from lots_twin.pipeline.coverage import Ring  # noqa: E402
from lots_twin.pipeline.footprint import evaluate_scenes, municipality_ring  # noqa: E402
from lots_twin.pipeline.phase1 import band_max, build_context, build_vector, resolve_window, scl_histogram  # noqa: E402
from lots_twin.pipeline.product import read_product  # noqa: E402
from lots_twin.pipeline.runner import evaluate_scene  # noqa: E402
from lots_twin.pipeline.storage import write_evaluations  # noqa: E402
from lots_twin.pipeline.territory import read_municipality  # noqa: E402
from lots_twin.pipeline.thresholds import min_pct_for  # noqa: E402
from lots_twin.pipeline.usable_coverage import usable_coverage  # noqa: E402

LAYER = ROOT / "data/territories/MGN_ADM_MPIO_GRAFICO.geojson"
CONFIG = ROOT / "config/territories.yaml"
RULES = ROOT / "config/rules/v1.yaml"
FACTS = ROOT / "data/phase1/facts.json"
WINDOW = ROOT / "data/phase1/window.json"
SCRATCH = ROOT / "data/raw/phase1"
BANDS = re.compile(r"IMG_DATA/R10m/.*_(B02|B03|B04|B08)_10m\.jp2$")
SCL = re.compile(r"IMG_DATA/R20m/.*_SCL_20m\.jp2$")


def load_window(today: date) -> dict[str, str]:
    """The window of this project's runs: fixed in window.json the first time, reused afterwards."""
    stored = json.loads(WINDOW.read_text(encoding="utf-8")) if WINDOW.exists() else None
    window = resolve_window(stored, today)
    if stored is None:
        WINDOW.parent.mkdir(parents=True, exist_ok=True)
        WINDOW.write_text(json.dumps(window, indent=2), encoding="utf-8")
    return window


def search(window: dict[str, str]) -> list[dict[str, Any]]:
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, window["start"], window["end"], 100)
    products, _ = cdse.search_all(url, None)
    return products


def measure(zip_path: Path, city: Ring) -> dict[str, Any]:
    """Facts of one downloaded product: metadata, SCL histogram inside the city, largest DN, and the raster CRS."""
    meta = read_product(zip_path)
    work = zip_path.with_suffix(".d")
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        bands: list[Path] = []
        for name in (n for n in names if BANDS.search(n)):
            target = work / Path(name).name
            target.write_bytes(archive.read(name))
            bands.append(target)
        scl_name = next(n for n in names if SCL.search(n))
        scl_path = work / Path(scl_name).name
        scl_path.write_bytes(archive.read(scl_name))
    with rasterio.open(scl_path) as src:
        crs_file = src.crs.to_epsg()
    return {"meta": meta, "histogram": scl_histogram(scl_path, city), "max_dn": band_max(bands), "crs_file": crs_file}


def clean_work(zip_path: Path) -> None:
    zip_path.unlink(missing_ok=True)
    work = zip_path.with_suffix(".d")
    if work.exists():
        for leftover in work.glob("*"):
            leftover.unlink(missing_ok=True)
        work.rmdir()


def record_scene(
    item: dict[str, Any],
    city_ring: Ring,
    props: dict[str, Any],
    session: cdse.LoginSession,
    covered_pct: float | None,
    footprint_ok: bool,
) -> dict[str, Any]:
    zip_path = SCRATCH / f"{item['name']}.zip"
    try:
        got = cdse.download_with_md5(item["id"], session.token(), zip_path)
        published = cdse.md5_from_product(item["product"])
        facts = measure(zip_path, city_ring)
        usable = usable_coverage(c for c, n in facts["histogram"].items() for _ in range(n))
        ctx = build_context(
            facts["meta"],
            hashes=(published, got["md5"]),
            crs_file=facts["crs_file"],
            footprint_valid=footprint_ok,
            bbox_matches_raster=footprint_ok,
            covered_pct=covered_pct,
            max_dn=facts["max_dn"],
            usable_coverage_pct=usable,
        )
        vector = build_vector(props, True, date.today())
        return {
            "status": "ok",
            "ctx": ctx,
            "vector": vector,
            "histogram": facts["histogram"],
            "usable_coverage_pct": usable,
            "max_dn": facts["max_dn"],
            "md5_match": got["md5"] == published,
        }
    except Exception as exc:  # noqa: BLE001  # one scene must not stop the run; the reason is kept
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    finally:
        clean_work(zip_path)


def facts_record(rec: dict[str, Any]) -> dict[str, Any]:
    """The measurement part of a scene record. Zone and code are not stored: they are derived by recalc_zones.py."""
    return {k: v for k, v in rec.items() if k not in ("ctx", "vector", "zone", "code")}


def main() -> int:
    city = read_municipality(LAYER, "08001")
    props = next(
        f["properties"]
        for f in json.loads(LAYER.read_text(encoding="utf-8"))["features"]
        if f["properties"]["mpio_cdpmp"] == "08001"
    )
    min_pct = min_pct_for("08001", CONFIG)
    window = load_window(date.today())
    print(f"window {window['start']} to {window['end']} (fixed in {WINDOW.name})")
    products = search(window)
    rows = evaluate_scenes(products, city, min_pct=min_pct)
    covered = [r["name"] for r in rows if r["status"] == "covered"]
    targets = [p for p in products if p.get("Name") in covered and p.get("Id")]
    done: dict[str, Any] = json.loads(FACTS.read_text(encoding="utf-8")) if FACTS.exists() else {}
    pending = [p for p in targets if p["Name"] not in done]
    print(f"{len(targets)} covering scenes, {len(pending)} to measure, threshold {min_pct}%")
    user = os.environ.get("CDSE_USERNAME") or input("Correo de Copernicus: ")
    session = cdse.LoginSession()
    session.login(user, cdse.strip_paste_markers(getpass.getpass("Contrasena (oculta): ")))
    catalog = load_catalog(RULES)
    run_id, commit = str(uuid.uuid4()), "phase1"
    evals: list[dict[str, str | None]] = []
    run_zones: dict[str, str] = {}
    for p in pending:
        item = {"name": p["Name"], "id": p["Id"], "product": p}
        row = next(r for r in rows if r["name"] == p["Name"])
        footprint_ok = row["status"] == "covered"
        rec = record_scene(item, municipality_ring(city), props, session, row.get("area_pct", 100.0), footprint_ok)
        run_zone = None
        if rec["status"] == "ok":
            scene_rows, zone, _code = evaluate_scene(
                p["Name"], "08001", rec.pop("ctx"), rec.pop("vector"), catalog, run_id, commit
            )
            evals.extend(scene_rows)
            run_zone = zone.value
            run_zones[p["Name"]] = run_zone
        done[p["Name"]] = facts_record(rec)
        FACTS.parent.mkdir(parents=True, exist_ok=True)
        FACTS.write_text(json.dumps(done, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{rec['status']:<6} {p['Name']}  {run_zone or rec.get('error', '')}")
    if evals:
        out = write_evaluations(evals, ROOT / "data/runs" / f"phase1-{datetime.now(UTC):%Y%m%d%H%M%S}.parquet")
        print("evaluations written to", out)
    counts: dict[str, int] = {}
    for zone_name in run_zones.values():
        counts[zone_name] = counts.get(zone_name, 0) + 1
    print(
        json.dumps(
            {
                "measured_scenes": len(done),
                "zones_of_this_run": counts,
                "note": "zones are produced by scripts/recalc_zones.py",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
