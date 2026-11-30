"""Record the audit round 1 decisions in the contract.

Usage (from the repo root): python3 scripts/patch_contract_round1.py
Each replacement is skipped, with a message, if its text is not found or already applied.
"""

from pathlib import Path

PATH = Path("docs/contract/data-contract-v0.4.md")

EDITS = [
    (
        "A1 checks `data/raw/<scene_id>`;",
        "A1 checks for the finished file `data/raw/<scene_id>.zip` (a `.part` file never counts);",
    ),
    (
        "Availability verified in probe PR1 |",
        "It detects corruption, not deliberate tampering. Present for 87 of 87 products in probe PR1 |",
    ),
    (
        "Hash matches and the file opens |",
        "Hash matches and the file is known to open (unknown if it was not checked) |",
    ),
    (
        "Everything it needs arrives measured in `context`.",
        "Everything it needs arrives measured in `context`. An impossible measurement (for example a percentage "
        "outside 0 to 100) is a `ContractError`, never a rule result.",
    ),
    (
        "carrying the layer check code (for example `DQ-541`) in `dq_code` (F2).",
        "carrying the layer check code (for example `DQ-541`) in `dq_code` (F2). A layer fact that was not "
        "provided is never assumed to be fine: it blocks the track with `DQ-506`.",
    ),
    (
        "verified in probe PR1.",
        "verified in probe PR1. A download is written as a `.part` file and renamed only when its size matches "
        "what the server announced, and the token is only sent to Copernicus hosts.",
    ),
    (
        "CI runs the unit tests, the 20 case fixtures and the diagram check on every push",
        "CI runs `make check` (format, lint, strict types, security, dead code, complexity, tests with coverage) "
        "and the diagram check on every push",
    ),
]

if not PATH.exists():
    raise SystemExit(f"{PATH} not found: run this from the repository root")
text = PATH.read_text(encoding="utf-8")
for old, new in EDITS:
    if new in text:
        print("already applied:", old[:50])
    elif old in text:
        text = text.replace(old, new, 1)
        print("applied:        ", old[:50])
    else:
        print("NOT FOUND:      ", old[:50])
PATH.write_text(text, encoding="utf-8")
