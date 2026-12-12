# 0006. Baseline 05.12: documentation check (10 dic 2026)

Maintainer: `racosta-data`. Question: does processing baseline 05.12 change the radiometric offset, so that the
supported list (S2) and rule C2 are still right for it?

## What the official sources say

- **Offset by baseline, not by date.** ESA documents BOA_ADD_OFFSET as a band-dependent constant that is set by the
  processing baseline, from PB 04.00 (25 Jan 2022) onward. Reflectance = (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE.
- **Value.** For PB 04.00 and 05.09 the FAQ gives L2A_SR = (DN - 1000) / 10000, consistent with the -1000 read in
  the real 05.11 product.
- **05.12 announcement (ESA).** The announcement describes PSD 15.1, TLM markers and minor corrections to the Level-1
  masks. It does not mention any change to the radiometric offset or quantification.

## What this does not prove

- No ESA page found states the BOA_ADD_OFFSET value of 05.12 explicitly. The conclusion rests on the announcement
  not changing radiometry and on the rule that the offset follows the baseline.
- The announcement page carries an inconsistent year in its body (it says 2025 for a January 2026 publication).
  This does not change the conclusion, but it is noted.

## Decision

1. The supported list keeps 05.12 (no change).
2. Rule C2 already reads the offset from each product's metadata and refuses a scene whose offset is not -1000. It
   therefore checks 05.12 scene by scene, with no extra work.
3. The check that closes this question with evidence is one downloaded 05.12 product: its MTD_MSIL2A.xml must show
   BOA_ADD_OFFSET -1000 in every band. This is recorded as pending, to be done with the calibration run.

## Verified

On 12 Dec 2026, `scripts/verify_baseline.py` read one real product of baseline 05.12:

- Product: `S2A_MSIL2A_20260919T153641_N0512_R068_T18PWT_20260919T232952.SAFE`
- Baseline in the metadata: 05.12
- Bands with BOA_ADD_OFFSET: 13, every one equal to -1000
- MD5 of the downloaded zip equal to the published one
- Verdict: passed. The raw verdict is kept under `data/probes/` and is not versioned.

The supported list is unchanged: 05.12 stays. Rule C2 keeps checking the offset of every scene.

## Still open

- Re-run the check when a new processing baseline appears in the catalogue. A new baseline is not supported until
  it passes this check.
