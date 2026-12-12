# 0010. Publication reads only data/phase1/zones-current.json (11 dic 2026)

Maintainer: `racosta-data`. Status: approved by the maintainer in conversation, 11 Dec 2026.

## Decision

1. **The publication takes its zones only from `data/phase1/zones-current.json`.** That file is the current zone of each
   measured scene, under the rules in force (C3 at 50%, classes 2 and 7 not observed, decision 0009).
2. **`data/phase1/facts.json` holds measurements, not zones.** Its `zone` field is the zone at the time of the run that
   wrote it, and may be out of date. Nothing downstream reads zones from it.
3. **When the publication is written, it requires the zones file as an explicit argument** and refuses to start if the
   path points to `facts.json` or to any file without the `zones-current` name.
4. **Every new zones file is produced by `scripts/recalc_zones.py` from the histograms.** A zones file is never edited
   by hand.

## Confirmed by the maintainer

- The definitions of the vector track (V1 geometry, V3 attributes, V4 DANE code and layer version) and of B2 (footprint
  and bounding box) as implemented in the phase 1 run. Confirmed in conversation on 11 Dec 2026.

## Still pending

- Verification of the baseline 05.12 against a real product of that baseline: BOA_ADD_OFFSET must be -1000 in every band.
- The publication itself, which does not exist yet. Rule 3 applies when it is written.

## Why

The phase 1 run writes two kinds of data: what was measured and what each scene means under the current rules. A
zone copied from an older run can look valid after the rule has changed. Separating the two, and naming the file that
holds the current zones, removes the ambiguity.
