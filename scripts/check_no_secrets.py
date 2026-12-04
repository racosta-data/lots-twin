#!/usr/bin/env python3
"""Block secrets and data files before they reach git.

Modes (exactly one):
    --staged         what is about to be committed (used by the git hook; reads the staged version)
    --tracked        every file git tracks right now (used by make check and CI)
    --range A..B     every file touched by every commit in the range (used by CI on pull requests, so a
                     secret that was added and removed inside the same pull request is still caught)

It only needs git and the standard library. It never prints the matched text, only the file, the line
and the rule, so a log never becomes a second leak. Exit codes: 0 clean, 1 found something, 2 usage or git error.
A line can opt out with the marker "secret-scan: allow".
"""

import argparse
import re
import shutil
import subprocess
import sys

ALLOW_MARK = "secret-scan: allow"
MAX_BYTES = 1_000_000

ALLOWED_PATHS = re.compile(r"(^|/)\.env\.(example|sample|template)$|(^|/)\.gitkeep$")
FORBIDDEN_PATHS = [
    ("environment file", re.compile(r"(^|/)\.env(\.[^/]+)?$")),
    ("data folder", re.compile(r"^data/")),
    ("python cache", re.compile(r"(^|/)__pycache__/|\.py[cod]$")),
    ("coverage file", re.compile(r"(^|/)\.coverage(\.[^/]*)?$")),
    ("satellite or bulk data", re.compile(r"\.(zip|safe|jp2|tif|tiff|parquet)$", re.IGNORECASE)),
    ("key file", re.compile(r"\.(pem|key|p12|pfx)$|(^|/)id_(rsa|ed25519)$")),
    ("virtualenv or node modules", re.compile(r"(^|/)(\.venv|node_modules)/")),
]
CONTENT_RULES = [
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{50,}\b")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "assigned secret",
        re.compile(
            r"(?i)\b[\w-]*(secret|passwd|password|token|api[_-]?key)[\w-]*['\"]?\s*[=:]\s*['\"]?(?![\w.\-/+=]*\()[A-Za-z0-9_\-/+=.]{20,}"
        ),
    ),
]


def git(*args: str) -> bytes:
    exe = shutil.which("git")
    if exe is None:
        raise SystemExit("error: git was not found")
    try:
        return subprocess.run([exe, *args], check=True, capture_output=True).stdout  # noqa: S603
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"error: git {' '.join(args[:2])} failed: {exc.stderr.decode(errors='replace').strip()}"
        ) from exc


def names(*args: str) -> list[str]:
    return [n for n in git(*args).decode("utf-8", "replace").split("\0") if n]


def targets(args: argparse.Namespace) -> list[tuple[str, str]]:
    """(reference, path) pairs. The reference says which version of the file to read."""
    if args.staged:
        return [(":", n) for n in names("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")]
    if args.tracked:
        return [(":", n) for n in names("ls-files", "-z")]
    pairs: list[tuple[str, str]] = []
    for commit in git("rev-list", args.range).decode().split():
        found = names("diff-tree", "--no-commit-id", "--name-only", "-r", "--root", "-z", "--diff-filter=ACMR", commit)
        pairs.extend((f"{commit}:", n) for n in found)
    return list(dict.fromkeys(pairs))


def scan_path(path: str) -> list[str]:
    if ALLOWED_PATHS.search(path):
        return []
    return [f"{path}: {label} must not be committed" for label, rule in FORBIDDEN_PATHS if rule.search(path)]


def scan_text(path: str, data: bytes) -> list[str]:
    if len(data) > MAX_BYTES or b"\0" in data[:8000]:
        return []
    found = []
    for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        if ALLOW_MARK in line:
            continue
        found.extend(f"{path}:{number}: looks like a {label}" for label, rule in CONTENT_RULES if rule.search(line))
    return found


def read_blob(reference: str, path: str) -> bytes:
    try:
        return git("show", f"{reference}{path}")
    except SystemExit:
        return b""  # a file that cannot be read (for example a submodule) is skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--tracked", action="store_true")
    mode.add_argument("--range", metavar="A..B")
    args = parser.parse_args()
    pairs = targets(args)
    problems: list[str] = []
    for reference, path in pairs:
        problems.extend(scan_path(path))
        if not scan_path(path):
            problems.extend(scan_text(path, read_blob(reference, path)))
    if problems:
        print(
            "BLOCKED: nothing sensitive may be committed. Remove it, add it to .gitignore, and rotate any real secret."
        )
        print("\n".join(sorted(set(problems))))
        return 1
    print(f"OK: {len(pairs)} file(s) checked, no secrets or data files found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
