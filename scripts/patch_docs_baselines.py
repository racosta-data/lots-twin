"""Update the supported-baseline list in the docs after probe PR1.

Usage: python3 scripts/patch_docs_baselines.py   (from the repo root)
"""

from pathlib import Path

OLD = "04.00, 05.00, 05.09, 05.10, 05.11"
NEW = "04.00, 05.00, 05.09, 05.10, 05.11, 05.12, 05.13"

for path in sorted(list(Path("docs/contract").glob("*.md")) + list(Path("docs/decisions").glob("0001*.md"))):
    text = path.read_text(encoding="utf-8")
    if OLD in text and NEW not in text:
        path.write_text(text.replace(OLD, NEW), encoding="utf-8")
        print("updated", path)
    else:
        print("unchanged", path)
