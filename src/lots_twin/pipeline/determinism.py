import hashlib
import json
from collections.abc import Sequence

VOLATILE = {"run_id", "evaluated_at"}


def stable_hash(rows: Sequence[dict[str, str | None]]) -> str:
    """Hash of canonical content: sorted rows, canonical JSON, no timestamps or run ids.
    Never hash raw file bytes that embed metadata (contract section 7.4)."""
    clean = [{k: v for k, v in sorted(r.items()) if k not in VOLATILE} for r in rows]
    clean.sort(key=lambda r: (str(r["scene_id"]), str(r["cell"])))
    payload = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()
