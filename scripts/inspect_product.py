"""Send a downloaded Sentinel-2 product through the maze with the facts it can really provide.

Usage (from the repo root, with the venv active):
    python scripts/inspect_product.py                 # the latest product in data/raw/probe/
    python scripts/inspect_product.py path/to/product.zip

It reads only the two metadata files and the file names inside the zip. The facts the product cannot give by
itself (CRS cross-check, footprint, territory coverage, usable coverage) stay absent, so the maze reports
UNKNOWN there: nothing is assumed. The C3 threshold used is the simulation placeholder (80), not a real value.
"""

import argparse
import dataclasses
import glob
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.domain.models import Context  # noqa: E402
from lots_twin.domain.routing import route_zone  # noqa: E402
from lots_twin.pipeline.catalog import load_catalog  # noqa: E402
from lots_twin.pipeline.product import facts_for_context, read_product  # noqa: E402

PLACEHOLDER = {"C3": {"min_usable_coverage_pct": 80}}


def latest(pattern: str) -> Path | None:
    found = sorted(glob.glob(str(ROOT / pattern)))
    return Path(found[-1]) if found else None


def download_facts(zip_path: Path) -> dict[str, Any]:
    """A2 facts from the latest probe report, only if it is about this very file and the MD5 matched."""
    report = latest("data/probes/pr1-*.json")
    if report is None:
        return {}
    download = json.loads(report.read_text(encoding="utf-8")).get("download", {})
    if download.get("md5_matches") is True and Path(str(download.get("path"))).name == zip_path.name:
        return {"hash_published": download["published_md5"], "hash_received": download["md5"]}
    return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("zip", nargs="?")
    args = parser.parse_args()
    zip_path = Path(args.zip) if args.zip else latest("data/raw/probe/*.zip")
    if zip_path is None or not zip_path.is_file():
        print("No product found. Download one first: python scripts/pr1_probe.py --download --password-auth")
        return 2
    meta = read_product(zip_path)
    print(json.dumps(dataclasses.asdict(meta), indent=2))
    if meta.nodata_pixel_pct:
        print(f"\nNOTE: {meta.nodata_pixel_pct}% of this tile has no data: it is only partly covered.")
        print("Whether the territory is inside the covered part needs the footprint (probe PR2).")
    facts = {"scene_in_registry": False, "file_opens": True, **download_facts(zip_path), **facts_for_context(meta)}
    catalog = load_catalog(ROOT / "config/rules/v1.yaml", overrides=PLACEHOLDER, allow_pending=True)
    outcomes = catalog.maze.evaluate(Context(**facts))
    print("\nvector track: not evaluated (there is no territory layer yet)")
    print("C3 threshold: simulation placeholder (80), not a calibrated value\n")
    for o in outcomes:
        sub = f" / {o.result.subreason.value}" if o.result.subreason else ""
        code = f"  {o.result.code.value}" if o.result.code else ""
        print(f"{o.cell}  {o.result.state.value}{sub}{code}  ({o.result.measured})")
    zone, code = route_zone(outcomes)
    print(f"\nzone: {zone.value}   code: {code.value if code else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
