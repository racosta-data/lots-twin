"""Collect one C3 value per covering scene, from its SCL mask. Downloads real products (about 650 MB each).

Usage (from the repo root, with the venv active):
    python scripts/calibrate_c3.py --dry-run        # lists the scenes and the volume. Downloads nothing.
    python scripts/calibrate_c3.py                  # asks you to type SI, then downloads and reads one at a time

Your password is asked once, hidden, and kept only in memory. Results go to data/calibration/c3.json and a run
can be stopped and resumed: scenes already recorded are not read again. The threshold is NOT set here: the script
prints a proposal from the histogram, which needs your approval and a new rule version.
"""

import argparse
import getpass
import json
import os
import re
import sys
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.calibration import (  # noqa: E402
    covered_products,
    load_results,
    pending,
    read_scene,
    save_results,
    total_bytes,
    values,
)
from lots_twin.pipeline.footprint import evaluate_scenes  # noqa: E402
from lots_twin.pipeline.learning import suggest_threshold  # noqa: E402
from lots_twin.pipeline.territory import read_municipality  # noqa: E402
from lots_twin.pipeline.usable_coverage import usable_coverage_in_city  # noqa: E402

LAYER = ROOT / "data" / "territories" / "MGN_ADM_MPIO_GRAFICO.geojson"
RESULTS = ROOT / "data" / "calibration" / "c3.json"
SCRATCH = ROOT / "data" / "raw" / "calibration"
SCL = re.compile(r"IMG_DATA/R20m/.*_SCL_20m\.jp2$")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--results", default=str(RESULTS))
    return ap.parse_args()


def search(months: int) -> list[dict[str, Any]]:
    end = date.today()
    start = end - timedelta(days=30 * months)
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, start.isoformat(), end.isoformat(), 100)
    products, _ = cdse.search_all(url, None)
    return products


def select(products: list[dict[str, Any]], city: Any) -> list[dict[str, Any]]:
    selected = covered_products(evaluate_scenes(products, city), products)
    md5 = {p["Name"]: cdse.md5_from_product(p) for p in products}
    for item in selected:
        item["published_md5"] = md5.get(item["name"])
    return selected


def report_volume(selected: list[dict[str, Any]]) -> None:
    gb = total_bytes(selected) / 1e9
    print(f"covering scenes to read: {len(selected)}, about {gb:.1f} GB")
    for mbps in (8, 20):
        print(f"  at {mbps} MB/s: about {total_bytes(selected) / (mbps * 1e6) / 3600:.1f} hours")


def measure(zip_path: str, name: str) -> float | None:
    with zipfile.ZipFile(zip_path) as archive:
        member = next(n for n in archive.namelist() if SCL.search(n))
    city = read_municipality(LAYER, "08001")
    return usable_coverage_in_city(f"/vsizip/{zip_path}/{member}", city.polygons[0][0])


def main() -> int:
    args = parse_args()
    city = read_municipality(LAYER, "08001")
    selected = select(search(args.months), city)
    report_volume(selected)
    if args.dry_run:
        return 0
    if (
        input(
            f"Download {len(selected)} products (about {total_bytes(selected) / 1e9:.0f} GB)? Type SI to continue: "
        ).strip()
        != "SI"
    ):
        print("cancelled: nothing was downloaded")
        return 0
    results_path = Path(args.results)
    scenes = load_results(results_path)
    todo = pending(selected, scenes)
    print(f"{len(scenes)} already recorded, {len(todo)} to read")
    if not todo:
        return report(scenes)
    user = os.environ.get("CDSE_USERNAME") or input("Copernicus account email: ")
    session = cdse.LoginSession()
    session.login(user, cdse.strip_paste_markers(getpass.getpass("Copernicus account password (hidden): ")))
    for item in todo:
        started = time.time()
        zip_path = SCRATCH / f"{item['name']}.zip"

        def download(pid: str, dest: str) -> dict[str, Any]:
            return cdse.download_with_md5(pid, session.token(), dest)

        record = read_scene(item, download, measure, zip_path)
        scenes[item["name"]] = record
        save_results(results_path, scenes)
        value = record.get("usable_coverage_pct", "")
        print(f"{record['status']:<13} {item['name']}  {value}  ({time.time() - started:.0f} s)")
    return report(scenes)


def report(scenes: dict[str, Any]) -> int:
    counts: dict[str, int] = {}
    for r in scenes.values():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps({"recorded": len(scenes), **counts}, indent=2))
    vals = values(scenes)
    if len(vals) >= 10:
        print("proposal (needs approval, not applied):", json.dumps(suggest_threshold(vals)))
    else:
        print(f"{len(vals)} values read: too few to propose a threshold (needs at least 10)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
