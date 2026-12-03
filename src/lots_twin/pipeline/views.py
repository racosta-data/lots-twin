from typing import Any

import duckdb

from ..domain.errors import ContractError

CELL_MEMORY_SQL = """
SELECT cell, territory_code,
       count(*) FILTER (WHERE state = 'PASS')    AS pass_count,
       count(*) FILTER (WHERE state = 'FAIL')    AS fail_count,
       count(*) FILTER (WHERE state = 'UNKNOWN' AND subreason <> 'NOT_EVALUATED') AS unknown_count,
       min(evaluated_at) AS first_seen,
       max(evaluated_at) AS last_seen,
       max(evaluated_at) FILTER (WHERE state <> 'PASS' AND subreason IS DISTINCT FROM 'NOT_EVALUATED') AS last_non_pass
FROM read_parquet(?)
GROUP BY cell, territory_code
ORDER BY territory_code, cell
"""

DRIFT_SQL = """
SELECT run_id, cell,
       count(*) FILTER (WHERE state IN ('PASS','FAIL')) AS evaluated,
       count(*) FILTER (WHERE state = 'FAIL')           AS failed,
       round(count(*) FILTER (WHERE state = 'FAIL')::DOUBLE
             / nullif(count(*) FILTER (WHERE state IN ('PASS','FAIL')), 0), 3) AS fail_rate
FROM read_parquet(?)
GROUP BY run_id, cell
HAVING count(*) FILTER (WHERE state IN ('PASS','FAIL')) >= ?
   AND count(*) FILTER (WHERE state = 'FAIL')::DOUBLE
       / count(*) FILTER (WHERE state IN ('PASS','FAIL')) > ?
ORDER BY run_id, cell
"""

Row = tuple[Any, ...]


def cell_memory(glob: str) -> list[Row]:
    """The persistent switch of the maze. Columns: cell, territory_code, pass_count, fail_count,
    unknown_count, first_seen, last_seen, last_non_pass."""
    return duckdb.execute(CELL_MEMORY_SQL, [glob]).fetchall()


def drift_alerts(glob: str, min_scenes: int = 5, max_fail_rate: float = 0.5) -> list[Row]:
    """Cells failing for more than max_fail_rate of the evaluated scenes in one run.
    Columns: run_id, cell, evaluated, failed, fail_rate. Usually the source changed (for example a new
    baseline), not the atmosphere."""
    if min_scenes < 1 or not 0 <= max_fail_rate <= 1:
        raise ContractError("min_scenes must be 1 or more and max_fail_rate between 0 and 1")
    return duckdb.execute(DRIFT_SQL, [glob, min_scenes, max_fail_rate]).fetchall()
