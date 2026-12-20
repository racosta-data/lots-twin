"""Read-only inventory of how OSM buildings carry height (decision 0013). Runs on your machine, no network.

Usage (repo root, venv active): python scripts/inventory_heights.py
Reads data/osm/buildings.geojsonseq, streams it, and writes data/osm/height-inventory.json. It reports counts and the
height values it cannot read; it never assigns a height to any building.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline.osm_local import inventory_heights  # noqa: E402

SOURCE = ROOT / "data/osm/buildings.geojsonseq"
REPORT = ROOT / "data/osm/height-inventory.json"


def main() -> int:
    if not SOURCE.exists():
        print(f"missing {SOURCE}: run scripts/measure_buildings_local.py first")
        return 2
    with SOURCE.open(encoding="utf-8") as fh:
        report = inventory_heights(fh)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("written:", REPORT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
