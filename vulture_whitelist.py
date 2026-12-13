"""Names that look unused today but are part of the contract. Listing them here is a conscious decision.

Each line is a reference that tells vulture the name is intentional.
"""

from lots_twin.domain.enums import DQCode, Subreason
from lots_twin.pipeline import cases, cdse, determinism, learning, runner, storage, views

Subreason.RULE_NOT_EFFECTIVE  # reserved: no effective rule version for a date (contract 3.2)
DQCode.DQ_570  # reserved: publication not verified, used when the publisher exists (contract 10)
views.cell_memory  # used by the learning layer and its tests, not yet by a CLI command
views.drift_alerts
storage.raw_file  # A1 will use these when the context builder exists
storage.scene_exists_in_raw
cdse.get_token_password  # fallback login used by scripts/pr1_probe.py
# Implemented and tested, waiting for the pipeline orchestration that will call them (phase L3)
cases.clean_vector
cases.Case.description  # documentation field of a case file
determinism.stable_hash
learning.suggest_threshold
runner.run_batch
# ProductMetadata fields: read through dataclasses.asdict() in scripts/inspect_product.py, which vulture cannot see
from lots_twin.pipeline.product import ProductMetadata  # noqa: E402

ProductMetadata.product_uri
ProductMetadata.processing_level
ProductMetadata.boa_quantification_value
ProductMetadata.epsg
ProductMetadata.cloudy_pixel_pct
ProductMetadata.saturated_pixel_pct
# Territory reader: tested now, called by the scene-footprint step (PR2) next
from lots_twin.pipeline import territory  # noqa: E402

territory.read_municipality
territory.Municipality.department
# Coverage check (B3 by geometry): used by the scene-footprint step next
from lots_twin.pipeline import coverage  # noqa: E402

coverage.check_coverage
coverage.Coverage.covered
# Footprint evaluation: run by scripts/footprint_coverage.py (the catalogue-wide check)
from lots_twin.pipeline import footprint  # noqa: E402

footprint.parse_footprint
footprint.municipality_ring
footprint.summary
# Usable coverage from the SCL raster (C3): called by the calibration run, once real rasters are read
from lots_twin.pipeline import usable_coverage  # noqa: E402

usable_coverage.usable_coverage_in_city

# B3 area threshold (decision 0007): used by the footprint evaluation in the next step
from lots_twin.pipeline import area, thresholds  # noqa: E402

area.area_coverage_pct
thresholds.min_pct_for
# Per-pixel observations (decision 0011): used by the pixel pass script on the maintainer's machine
from lots_twin.pipeline import pixels  # noqa: E402

pixels.save_checkpoint
pixels.load_checkpoint
pixels.write_counts
pixels.observed_mask
pixels.ObservationCounter.add
pixels.ObservationCounter.at_least
pixels.exactly_one
