"""Read what a Sentinel-2 L2A product says about itself, without opening a single pixel.

Only two metadata files and the list of file names are read, straight from the zip: nothing is extracted, so a
hostile archive cannot write anywhere. XML that declares a DTD or an entity is refused. Facts that the product
does not state stay absent (None); they are never guessed.
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree  # noqa: S405  # nosec B405 # DTDs and entities are refused before parsing

from ..domain.errors import ContractError

MAX_XML_BYTES = 5_000_000
MAIN_FILE = re.compile(r"^[^/]+/MTD_MSIL2A\.xml$|^MTD_MSIL2A\.xml$")
TILE_FILE = re.compile(r"(?:^|/)GRANULE/[^/]+/MTD_TL\.xml$")
BAND_FILE = re.compile(r"/IMG_DATA/R(?:10|20|60)m/[^/]+_(B\d{2}|B8A|SCL|TCI|AOT|WVP)_(?:10|20|60)m\.jp2$")
EPSG_CODE = re.compile(r"^EPSG:(\d{4,6})$")


@dataclass(frozen=True)
class ProductMetadata:
    product_uri: str | None
    processing_level: str | None
    baseline: str | None
    boa_quantification_value: int | None
    boa_add_offsets: dict[int, int]
    epsg: int | None
    cloudy_pixel_pct: float | None
    nodata_pixel_pct: float | None
    saturated_pixel_pct: float | None
    bands: tuple[str, ...]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _elements(root: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [e for e in root.iter() if _local(e.tag) == name]


def _text(root: ElementTree.Element, name: str) -> str | None:
    for element in _elements(root, name):
        return (element.text or "").strip() or None
    return None


def _parse(data: bytes, what: str) -> ElementTree.Element:
    upper = data.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ContractError(f"{what} declares a DTD or an entity: refused")
    try:
        return ElementTree.fromstring(data)  # noqa: S314  # nosec B314 # DTDs and entities were refused above
    except ElementTree.ParseError as exc:
        raise ContractError(f"{what} is not valid XML") from exc


def _percentage(root: ElementTree.Element, name: str) -> float | None:
    raw = _text(root, name)
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise ContractError(f"{name}={raw!r} is not a number") from exc
    if not 0 <= value <= 100:
        raise ContractError(f"{name}={value} is not a percentage between 0 and 100: an impossible measurement")
    return value


def _integer(root: ElementTree.Element, name: str) -> int | None:
    raw = _text(root, name)
    if raw is None:
        return None
    try:
        return int(float(raw))
    except ValueError as exc:
        raise ContractError(f"{name}={raw!r} is not a number") from exc


def _offsets(root: ElementTree.Element) -> dict[int, int]:
    found: dict[int, int] = {}
    for element in _elements(root, "BOA_ADD_OFFSET"):
        try:
            band, value = int(element.get("band_id", "")), int((element.text or "").strip())
        except ValueError as exc:
            raise ContractError("BOA_ADD_OFFSET needs an integer band_id and an integer value") from exc
        if found.setdefault(band, value) != value:
            raise ContractError(f"band {band} has two different BOA_ADD_OFFSET values")
    return found


def _epsg(root: ElementTree.Element) -> int | None:
    match = EPSG_CODE.match(_text(root, "HORIZONTAL_CS_CODE") or "")
    return int(match.group(1)) if match else None


def _bands(names: list[str]) -> tuple[str, ...]:
    found = {m.group(1) for n in names if (m := BAND_FILE.search(n))}
    return tuple(sorted(found))


def _find_one(names: list[str], pattern: re.Pattern[str], what: str) -> str:
    matches = [n for n in names if pattern.search(n)]
    if not matches:
        raise ContractError(f"not a Sentinel-2 L2A product: no {what}")
    if len(matches) > 1:
        raise ContractError(f"more than one {what} in the archive")
    return matches[0]


def _read(archive: zipfile.ZipFile, name: str) -> bytes:
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise ContractError(f"{name} is larger than {MAX_XML_BYTES} bytes")
    return archive.read(name)


def read_product(path: str | Path) -> ProductMetadata:
    """Metadata of a downloaded product (the zip as delivered by Copernicus)."""
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ContractError(f"{path} is not a valid zip archive") from exc
    with archive:
        names = archive.namelist()
        main = _parse(_read(archive, _find_one(names, MAIN_FILE, "MTD_MSIL2A.xml")), "MTD_MSIL2A.xml")
        tile = _parse(_read(archive, _find_one(names, TILE_FILE, "MTD_TL.xml")), "MTD_TL.xml")
    return ProductMetadata(
        product_uri=_text(main, "PRODUCT_URI"),
        processing_level=_text(main, "PROCESSING_LEVEL"),
        baseline=_text(main, "PROCESSING_BASELINE"),
        boa_quantification_value=_integer(main, "BOA_QUANTIFICATION_VALUE"),
        boa_add_offsets=_offsets(main),
        epsg=_epsg(tile),
        cloudy_pixel_pct=_percentage(tile, "CLOUDY_PIXEL_PERCENTAGE"),
        nodata_pixel_pct=_percentage(tile, "NODATA_PIXEL_PERCENTAGE"),
        saturated_pixel_pct=_percentage(tile, "SATURATED_DEFECTIVE_PIXEL_PERCENTAGE"),
        bands=_bands(names),
    )


def facts_for_context(meta: ProductMetadata) -> dict[str, Any]:
    """Only the maze facts this product can honestly provide. The others stay absent, and the maze says UNKNOWN.

    The offset is a single number only if every band states the same one; otherwise it is absent.
    """
    offsets = set(meta.boa_add_offsets.values())
    return {
        "baseline": meta.baseline,
        "bands": list(meta.bands),
        "metadata_offset": offsets.pop() if len(offsets) == 1 else None,
    }
