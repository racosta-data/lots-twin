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
