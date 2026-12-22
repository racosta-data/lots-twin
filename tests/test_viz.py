"""The visualization module reads only published artifacts and pins its libraries (decision 0014)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "viz" / "index.html"
ARTIFACTS = {"manifest.json"}


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_the_page_exists() -> None:
    assert PAGE.exists()


def test_the_page_reads_only_published_artifacts() -> None:
    reads = set(re.findall(r'(?:getJson|fetch)\("([^"]+)"', _page()))
    assert reads, "the page must read its data"
    assert reads <= ARTIFACTS, f"unexpected reads: {reads - ARTIFACTS}"


def test_maplibre_is_pinned_to_an_exact_version() -> None:
    assert "maplibre-gl@4.7.1" in _page()
    assert not re.search(r"maplibre-gl@(latest|\^|~|\d+(?!\.\d))", _page())


def test_external_resources_come_only_from_the_pinned_cdn() -> None:
    urls = re.findall(r'(?:src|href)="(https?://[^"]+)"', _page())
    allowed = ("https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/", "https://cdn.jsdelivr.net/npm/pmtiles@3.2.0/")
    assert urls and all(u.startswith(allowed) for u in urls)


def test_pmtiles_is_pinned_to_an_exact_version() -> None:
    assert "pmtiles@3.2.0/dist/pmtiles.js" in _page()
    assert not re.search(r"pmtiles@(latest|\^|~)", _page())


@pytest.mark.parametrize("forbidden", ["localStorage", "sessionStorage", "indexedDB"])
def test_no_browser_storage(forbidden: str) -> None:
    assert forbidden not in _page()


def test_the_base_style_is_the_pinned_openfreemap_liberty_style() -> None:
    assert 'style: "https://tiles.openfreemap.org/styles/liberty"' in _page()


def test_the_provider_3d_buildings_are_hidden() -> None:
    # Decision 0013: heights from the provider are estimates, so every extrusion layer of the base style is hidden.
    assert 'layer.type === "fill-extrusion"' in _page()
    assert '"visibility", "none"' in _page()


def test_the_3d_layer_uses_only_the_numeric_measured_height() -> None:
    page = _page()
    assert 'type: "fill-extrusion", source: "measured"' in page
    assert "pmtiles://measured.pmtiles" in page
    assert '["has", "height_m"]' in page
    assert '["to-number", ["get", "height_m"]]' in page


def test_the_view_starts_in_2d_and_a_button_tilts_it_to_read_the_3d() -> None:
    page = _page()
    assert 'id="toggle3d"' in page
    assert "pitch: tilted ? 60 : 0" in page
    assert "let tilted = true;" in page


def test_the_view_opens_tilted_in_3d() -> None:
    page = _page()
    assert "pitch: 60," in page
    assert "bearing: -20," in page


def test_the_observed_mask_is_a_soft_background_under_the_buildings() -> None:
    page = _page()
    assert page.index('id: "observed"') < page.index('id: "buildings-2d"') < page.index('id: "buildings-3d"')
    assert '"fill-opacity": 0.14' in page


def test_a_measured_building_can_be_audited_on_click() -> None:
    page = _page()
    assert 'map.on("click", "buildings-3d"' in page
    assert "OSM way:" in page
