# 0011. What the publication shows for Barranquilla (11 dic 2026)

Maintainer: `racosta-data`. Status: proposed, pending maintainer approval.

## Decision

1. **Unit of the map: one pixel of the municipality.** The map is built from the validated scenes only (zones from
   `data/phase1/zones-current.json`, decision 0010).
2. **A pixel is shown as observed** only if at least **two** validated scenes observe it, using the observed classes of
   decision 0009 (vegetation 4, bare soil 5, water 6, snow or ice 11). Two is the default of this conservative criterion.
   A single observation can be a misclassified cloud edge. The threshold is a parameter applied when the map is published;
   the pixel pass stores the count of observations per pixel, so changing the threshold never needs a new download.
3. **A pixel that no validated scene observes is shown as not observed.** It is never filled, interpolated, or painted
   with the colour of its neighbours.
4. **Each observed pixel carries the number of validated scenes that observe it.** The viewer may show it, so a single
   observation is visibly weaker than many.
5. **The map carries its own provenance:** the list of scenes used, the date range, the C3 threshold (50%), the observed
   classes, and the zones file it was built from.
6. **Scope: the municipality of Barranquilla (08001), within its official polygon.** Nothing outside the polygon is
   drawn. Other municipalities follow the same rules after this one passes its pilot.

## How it is run

- The pixel pass runs on the maintainer's machine, with the maintainer's Copernicus account, as the calibrations do.
  Credentials are never stored in the repository, in CI, or in GitHub secrets.
- The repository holds the code and its tests. CI checks the code with test data. CI never needs the real products.
- The pass writes its result under `data/` (not versioned). The publication reads that result, and the zones file, and
  nothing else.
- The pass reports how many pixels are observed by exactly one scene, so the threshold of rule 2 is checked against data.

## What this needs that does not exist yet

- The data so far are histograms per scene, not pixel values. The map needs a new pass that reads the SCL mask of each of
  the validated scenes, pixel by pixel, and combines them with rule 2. That pass downloads those scenes again (about
  55 products, roughly one to two hours). It is written as its own step, not hidden inside the publication.
- The publication script reads only the zones file and requires `--zones` (decision 0010).

## Not decided here

- The visual style and the colour scale. That is a presentation choice for the pilot.
- Hosting: a static file or a published page (decision S5). Decided when the publication is written.

## Why

A map that fills gaps looks complete and is wrong. The project exists to show what is observed and to say clearly
what is not. Every rule above follows from the principle of never inventing a value.
