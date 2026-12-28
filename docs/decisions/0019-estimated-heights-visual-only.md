# 0019. Estimated heights as a visual-only toggle (26 dic 2026)

Maintainer: `racosta-data`. Status: approved by the maintainer in conversation, 27 Dec 2026.

## Decision

1. The viewer may show the heights the base map provider estimates, behind a button that is off by default.
2. When on, the legend states they are estimates, not measurements.
3. These heights never enter the pipeline, the tiles, the manifest or any measured layer. The toggle only changes visibility.
4. The 15 measured heights of decision 0016 are unchanged and are never mixed with the estimates.
5. The estimates are offered only in light mode, because the dark style of the provider does not include them.

## Why

The user needs to see the city in 3D without changing what counts as a measurement. Keeping the estimates visual and labelled
serves that, and keeps the measured data exact.
