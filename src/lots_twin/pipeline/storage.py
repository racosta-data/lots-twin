import os
import re
from collections.abc import Sequence
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ..domain.errors import ContractError

COLUMNS = [
    "run_id",
    "scene_id",
    "territory_code",
    "cell",
    "state",
    "subreason",
    "measured_value",
    "threshold_applied",
    "rule_version",
    "dq_code",
    "code_version",
    "evaluated_at",
]
SCHEMA = pa.schema([(name, pa.string()) for name in COLUMNS])
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def safe_name(name: str) -> str:
    """A name that is safe to use as a file name. Names come from outside, so they are never trusted."""
    if not SAFE_NAME.fullmatch(name) or ".." in name:
        raise ContractError(f"unsafe file name: {name!r}")
    return name


def raw_file(raw_dir: str | Path, scene_id: str) -> Path:
    """Where a finished download of a scene lives."""
    return Path(raw_dir) / f"{safe_name(scene_id)}.zip"


def scene_exists_in_raw(raw_dir: str | Path, scene_id: str) -> bool:
    """A1 uses this. Only a finished file counts: a '.part' file left by a failed download never does."""
    return raw_file(raw_dir, scene_id).is_file()


def write_evaluations(rows: Sequence[dict[str, str | None]], path: str | Path) -> Path:
    """One Parquet file per run, written once and never modified. The write is atomic and refuses to overwrite."""
    for row in rows:
        if set(row) != set(COLUMNS):
            raise ContractError(f"evaluation row has columns {sorted(row)}, expected {sorted(COLUMNS)}")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".part")
    try:
        pq.write_table(pa.Table.from_pylist(list(rows), schema=SCHEMA), temp)
        with temp.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temp, target)  # atomic, and fails if the target already exists
    except FileExistsError as exc:
        raise FileExistsError(f"{target} already exists: evaluation files are write-once") from exc
    finally:
        temp.unlink(missing_ok=True)
    return target
