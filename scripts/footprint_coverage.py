"""Does each scene's footprint cover the municipality, at its approved threshold? Metadata only: no download.

Usage (from the repo root, with the venv active):
    python scripts/footprint_coverage.py                 # 12 months, Barranquilla (08001)
    python scripts/footprint_coverage.py --months 6

The threshold comes from config/territories.yaml (decision 0007): 100% for Barranquilla, the approved value for the
rest. Needs the official municipal layer in data/territories/ and internet access to the catalogue. The search needs
no token. Writes a report to data/probes/ with no credentials.
"""

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.footprint import evaluate_scenes, summary  # noqa: E402
from lots_twin.pipeline.territory import read_municipality  # noqa: E402
from lots_twin.pipeline.thresholds import min_pct_for  # noqa: E402

LAYER = ROOT / "data" / "territories" / "MGN_ADM_MPIO_GRAFICO.geojson"
CONFIG = ROOT / "config" / "territories.yaml"
CODE = "08001"


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--layer", default=str(LAYER))
    ap.add_argument("--out", default=str(ROOT / "data" / "probes"))
    return ap.parse_args()


def fetch(args: argparse.Namespace) -> list[dict[str, Any]]:
    end = date.today()
    start = end - timedelta(days=30 * args.months)
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, start.isoformat(), end.isoformat(), args.top)
    products, _ = cdse.search_all(url, None)
    return products


def main() -> int:
    args = parse_args()
    city = read_municipality(args.layer, CODE)
    min_pct = min_pct_for(CODE, CONFIG)
    products = fetch(args)
    rows = evaluate_scenes(products, city, min_pct=min_pct)
    counts = summary(rows)
    tiles = sorted({r["name"].split("_")[5] for r in rows if "_T" in r["name"] and len(r["name"].split("_")) > 5})
    print(f"municipality: {city.name} ({city.code}), {len(products)} products searched, threshold {min_pct}%")
    print(json.dumps(counts, indent=2))
    print(f"tiles seen: {tiles}")
    for r in rows:
        if r["status"] != "covered":
            print(f"  {r['status']:<14} {r['name']}")
    report = {
        "municipality": CODE,
        "months": args.months,
        "min_pct": min_pct,
        "summary": counts,
        "tiles": tiles,
        "rows": rows,
    }
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"footprint-{date.today().isoformat()}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"report written to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
