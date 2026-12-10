"""C3 calibration data: one usable-coverage value per scene, read from its SCL mask, with the rules that make the
run safe to repeat and to resume.

Rules: only scenes whose footprint covers the whole municipality are read (B3). A scene whose downloaded MD5 does
not match the published one is recorded as failed and gives no value. A scene already recorded is never read again.
The zip is removed after its value is recorded, so the disk holds one product at a time.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..domain.errors import ContractError

Record = dict[str, Any]


def covered_products(rows: list[dict[str, Any]], products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The products whose footprint covers the municipality, with the fields the download needs."""
    covered = {r["name"] for r in rows if r.get("status") == "covered"}
    return [
        {
            "name": p["Name"],
            "id": p["Id"],
            "size": p.get("ContentLength") or 0,
            "date": str((p.get("ContentDate") or {}).get("Start", ""))[:10],
        }
        for p in products
        if p.get("Name") in covered and p.get("Id")
    ]


def total_bytes(selected: list[dict[str, Any]]) -> int:
    return sum(int(s["size"]) for s in selected)


def load_results(path: Path) -> dict[str, Record]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), dict):
        raise ContractError(f"{path} is not a calibration results file")
    scenes: dict[str, Record] = data["scenes"]
    return scenes


def save_results(path: Path, scenes: dict[str, Record]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps({"scenes": scenes}, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def pending(selected: list[dict[str, Any]], done: dict[str, Record]) -> list[dict[str, Any]]:
    return [s for s in selected if s["name"] not in done]


def read_scene(
    item: dict[str, Any],
    download: Callable[[str, str], dict[str, Any]],
    measure: Callable[[str, str], float | None],
    zip_path: Path,
) -> Record:
    """Download one scene, check its MD5, read its SCL value, and remove the zip. Never raises for one scene's
    problem: the failure is recorded and the run goes on."""
    record: Record = {"date": item["date"], "status": "error"}
    try:
        got = download(item["id"], str(zip_path))
        published = item.get("published_md5")
        record.update(md5=got["md5"], published_md5=published)
        if published is None or got["md5"] != published:
            record["status"] = "md5 mismatch"
            return record
        value = measure(str(zip_path), item["name"])
        record.update(status="ok", usable_coverage_pct=value)
        return record
    except Exception as exc:  # one scene must not stop the run; the reason is kept  # noqa: BLE001
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    finally:
        zip_path.unlink(missing_ok=True)


def values(scenes: dict[str, Record]) -> list[float]:
    """Usable coverage values of the scenes that were read successfully."""
    return [
        float(r["usable_coverage_pct"])
        for r in scenes.values()
        if r.get("status") == "ok" and r.get("usable_coverage_pct") is not None
    ]
