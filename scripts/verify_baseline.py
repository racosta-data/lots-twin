"""Verify decision 0006 on a real product: processing baseline 05.12 must have BOA_ADD_OFFSET -1000 in all 13 bands.

Usage (repo root, venv active): python scripts/verify_baseline.py
Downloads ONE product of baseline 05.12 (about 650 MB), reads its metadata, removes the zip, and writes the verdict to
data/probes/baseline-05.12.json. Asks for the Copernicus login once; the password is never stored.
The verdict is PASS only if the product's baseline is 05.12 and every band has offset -1000.
"""

import getpass
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.product import ProductMetadata, read_product  # noqa: E402

BASELINE = "05.12"
BASELINE_TAG = "N0512"
BANDS = 13
OUT = ROOT / "data/probes/baseline-05.12.json"
WORK = ROOT / "data/raw/baseline"


def pick_product(products: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The first product of baseline 05.12 that has an Id (the processing baseline is in the product name)."""
    for p in products:
        if f"_{BASELINE_TAG}_" in str(p.get("Name", "")) and p.get("Id"):
            return p
    return None


def verdict(meta: ProductMetadata, baseline: str = BASELINE) -> dict[str, Any]:
    """PASS only if the baseline is 05.12 and every one of the 13 bands has offset -1000."""
    offsets = dict(sorted(meta.boa_add_offsets.items()))
    baseline_ok = meta.baseline == baseline
    offsets_ok = sorted(offsets) == list(range(BANDS)) and all(v == -1000 for v in offsets.values())
    return {
        "baseline": meta.baseline,
        "baseline_ok": baseline_ok,
        "bands_found": len(offsets),
        "offsets": offsets,
        "offsets_ok": offsets_ok,
        "passed": baseline_ok and offsets_ok,
    }


def main() -> int:
    end = date.today()
    start = end - timedelta(days=365)
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, start.isoformat(), end.isoformat(), 100)
    products, _ = cdse.search_all(url, None)
    product = pick_product(products)
    if product is None:
        print("no product of baseline 05.12 found in the last 12 months")
        return 2
    user = os.environ.get("CDSE_USERNAME") or input("Correo de Copernicus: ")
    session = cdse.LoginSession()
    session.login(user, cdse.strip_paste_markers(getpass.getpass("Contrasena (oculta): ")))
    WORK.mkdir(parents=True, exist_ok=True)
    zip_path = WORK / f"{product['Name']}.zip"
    try:
        got = cdse.download_with_md5(product["Id"], session.token(), zip_path)
        md5_match = got["md5"] == cdse.md5_from_product(product)
        result = verdict(read_product(zip_path))
    finally:
        zip_path.unlink(missing_ok=True)
    report = {"product": product["Name"], "md5_match": md5_match, **result}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {k: report[k] for k in ("product", "md5_match", "baseline", "bands_found", "offsets_ok", "passed")},
            indent=2,
        )
    )
    print(f"verdict written to {OUT}")
    return 0 if report["passed"] and md5_match else 1


if __name__ == "__main__":
    raise SystemExit(main())
