"""Recalculate the zone of every measured scene from its recorded SCL histogram. Reads only; writes a new file.

Usage (repo root, venv active): python scripts/recalc_zones.py
Reads data/phase1/facts.json and writes data/phase1/zones-current.json, a new file that is never overwritten.
It prints the scenes whose zone changes compared with the zone recorded in facts.json. Nothing is downloaded.
"""

import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline.usable_coverage import OBSERVED, usable_coverage  # noqa: E402

FACTS = ROOT / "data/phase1/facts.json"
OUT = ROOT / "data/phase1/zones-current.json"
RULES = ROOT / "config/rules/v1.yaml"


def recalc(facts: dict[str, Any], threshold: float) -> dict[str, dict[str, Any]]:
    """Zone of each measured scene under the current observed classes and the threshold."""
    result: dict[str, dict[str, Any]] = {}
    for name, rec in facts.items():
        if rec.get("status") != "ok" or not rec.get("histogram"):
            continue
        values = (c for c, n in ((int(k), v) for k, v in rec["histogram"].items()) for _ in range(n))
        pct = usable_coverage(values)
        zone = "validated" if pct is not None and pct >= threshold else "rejected"
        result[name] = {"usable_coverage_pct": pct, "zone": zone, "observed_classes": sorted(OBSERVED)}
    return result


def c3_threshold(rules_path: Path) -> float:
    """The usable coverage threshold of rule C3, read from the rules file. Not the B3 area threshold."""
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    return float(rules["scene_maze"]["C3"]["params"]["min_usable_coverage_pct"])


def main() -> int:
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    threshold = c3_threshold(RULES)
    current = recalc(facts, threshold)
    changed = [
        (k, facts[k].get("zone"), v["zone"], v["usable_coverage_pct"])
        for k, v in current.items()
        if facts[k].get("zone") != v["zone"]
    ]
    if OUT.exists():
        raise SystemExit(f"{OUT} already exists: it is never overwritten")
    OUT.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"C3 threshold {threshold}% | scenes: {len(current)} | validated now: "
        f"{sum(v['zone'] == 'validated' for v in current.values())}"
    )
    print(f"zones that change vs facts.json: {len(changed)}")
    for name, old, new, pct in changed:
        print(f"  {name[:44]}  {old} -> {new}  ({pct}%)")
    print(f"written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
