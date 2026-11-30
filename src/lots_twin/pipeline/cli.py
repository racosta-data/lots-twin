import argparse
import shutil
import subprocess
import uuid
from collections.abc import Sequence
from pathlib import Path

from ..domain.errors import ContractError
from .cases import Case, load_cases
from .catalog import RuleCatalog, load_catalog
from .runner import Row, evaluate_scene
from .storage import write_evaluations

SIM_OVERRIDES = {"C3": {"min_usable_coverage_pct": 80}}  # simulation placeholder, not a calibrated value


def _git_commit(root: Path) -> str:
    git = shutil.which("git")
    if git is None:
        return "unknown"
    try:
        # fixed arguments and a resolved executable: nothing here comes from outside
        args = [git, "rev-parse", "--short", "HEAD"]
        return subprocess.check_output(args, cwd=root, text=True, stderr=subprocess.DEVNULL).strip()  # noqa: S603
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _run_case(case: Case, catalog: RuleCatalog, run_id: str, commit: str) -> tuple[list[Row], bool]:
    rows, zone, code = evaluate_scene(case.id, "08001", case.ctx, case.vector, catalog, run_id, commit)
    ok = [r["state"] for r in rows] == case.cells and zone.value == case.zone and code == case.code
    print(f"{case.id}  {'MATCH' if ok else 'DIFF '}  {zone.value:<9} {code or 'none'}")
    return rows, ok


def simulate(root: Path, fixtures: str | None, parquet: str | None) -> int:
    catalog = load_catalog(root / "config/rules/v1.yaml", overrides=SIM_OVERRIDES, allow_pending=True)
    cases = load_cases(Path(fixtures) if fixtures else root / "tests/fixtures/cases")
    run_id, commit = str(uuid.uuid4()), _git_commit(root)
    print("NOTE: C3 threshold is a simulation placeholder (80), not a calibrated value.\n")
    rows: list[Row] = []
    differ = 0
    for case in cases:
        case_rows, ok = _run_case(case, catalog, run_id, commit)
        rows.extend(case_rows)
        differ += 0 if ok else 1
    print(f"\n{len(cases) - differ} match, {differ} differ")
    if parquet:
        try:
            print("written:", write_evaluations(rows, parquet))
        except FileExistsError as exc:
            print(f"error: {exc}")
            return 2
    return 1 if differ else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lots-twin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sim = sub.add_parser("simulate", help="run the manual-simulation cases through the maze")
    sim.add_argument("--root", default=".", help="repository root (default: the current folder)")
    sim.add_argument("--fixtures")
    sim.add_argument("--parquet", help="write the evaluation rows to this new Parquet file")
    args = parser.parse_args(argv)
    try:
        return simulate(Path(args.root).resolve(), args.fixtures, args.parquet)
    except (ContractError, OSError) as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
