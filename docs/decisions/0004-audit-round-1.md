# 0004. Audit round 1 (29 Nov 2026)

Every line of the code was read, then checked with ruff, mypy strict, bandit, vulture, xenon and branch coverage. Some findings came from the tools and some only from reading. Each fix is covered by a test that was shown to fail when the fix is removed (manual mutation, 21 of 21 caught).

## Findings and fixes

| # | Finding | Found by | Fix |
|---|---|---|---|
| 1 | A cut download left a file that A1 would read as an existing scene | Reading | Written as `.part`, renamed only when the size matches; `.part` never counts for A1 |
| 2 | `urllib` does not notice a cut stream when the server announces a length | Reading | The received size is compared with Content-Length |
| 3 | The token followed a next-page link to any host | Tool (bandit) and reading | Same-host check; refuses non-https |
| 4 | `urllib` kept the token on a redirect to another host | Reading | Redirect handler drops it outside Copernicus hosts |
| 5 | Search silently stopped after 5 pages and read a malformed page as zero products | Reading | Raises instead of returning a partial or empty list |
| 6 | Published MD5 compared case-sensitively | Reading | Lower-cased |
| 7 | Territory-layer facts defaulted to True: a forgotten fact meant OK | Reading | Defaults are None; None blocks the track with DQ-506 |
| 8 | A2 passed when it was not known whether the file opens | Reading | UNKNOWN / DQ-506 |
| 9 | Impossible measurements (a percentage of 120) could pass or fail a rule | Reading | `ContractError` when the context is built |
| 10 | An inconsistent Result (a PASS with a code) could be created | Reading | Invariants enforced in the Result |
| 11 | The catalog accepted status typos, out-of-range values, overrides on active cells and a missing effective date | Reading | Strict validation, every failure is a `ContractError` |
| 12 | Shared mutable list between test contexts | Reading | `clean_facts()` returns a fresh dictionary |
| 13 | Duplicate scene ids in a batch ended as a misleading conservation error | Reading | Explicit check |
| 14 | `assert` guarded the 9-row invariant and disappears under `python -O` | Tool (bandit) | `ContractError` |
| 15 | Evaluation file: check-then-write race and a possible half-written file | Reading | Temp file, fsync, atomic `os.link` that refuses to overwrite |
| 16 | SQL text built with string formatting | Reading | Bound parameters |
| 17 | Histogram dropped the value 100 for bin widths that do not divide 100; out-of-range values were ignored silently | Reading | Validation; the value 100 is tested in the last bin |
| 18 | File names from the server used in paths | Reading | `safe_name`; product ids validated |
| 19 | CLI depended on the install location and crashed with a traceback | Reading | `--root`, clean errors |
| 20 | CI tools not pinned | Reading | Diagram checker pinned to exact versions; CI runs `make check` |

## Result

`make check`: ruff format and lint, mypy strict (20 files), bandit, vulture, xenon (every function B or better), 195 tests, 99% coverage and 100% branch coverage in `domain/`.

Accepted bandit items (all false positives): the cell state named `PASS`, the public token URL, clearing a password variable, and one fixed `git rev-parse` call. They are marked in the code with their reason, or skipped in `pyproject.toml` (B404, B603) with a note to revisit.

## Not done in this round

- Property-based tests and a full mutation run (round 2). The 21 manual mutations cover the critical lines only.
- A real dependency lockfile: `make lock` takes a snapshot, but a resolver tool needs maintainer approval.
- The context is still not lazy (contract 6.4). It needs the code that measures real files.
- Contract traceability matrix (round 3).
