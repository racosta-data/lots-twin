import zipfile
from pathlib import Path

import pytest

from lots_twin.domain.errors import ContractError
from lots_twin.pipeline.product import facts_for_context, read_product
from tests.helpers import MAIN_XML, SAFE, make_product_zip


def test_a_real_shaped_product_is_read_completely(tmp_path: Path) -> None:
    meta = read_product(make_product_zip(tmp_path / "p.zip"))
    assert meta.product_uri == SAFE
    assert (meta.processing_level, meta.baseline, meta.boa_quantification_value) == ("Level-2A", "05.11", 10000)
    assert meta.boa_add_offsets == dict.fromkeys(range(13), -1000)
    assert (meta.epsg, meta.cloudy_pixel_pct, meta.nodata_pixel_pct) == (32618, 0.172018, 41.444355)
    assert meta.saturated_pixel_pct == 0.0
    assert meta.bands == ("B01", "B02", "B03", "B04", "B05", "B08", "SCL", "TCI")


def test_the_facts_for_the_maze_are_only_what_the_product_states(tmp_path: Path) -> None:
    facts = facts_for_context(read_product(make_product_zip(tmp_path / "p.zip")))
    assert facts == {
        "baseline": "05.11",
        "bands": ["B01", "B02", "B03", "B04", "B05", "B08", "SCL", "TCI"],
        "metadata_offset": -1000,
    }


def test_different_offsets_between_bands_give_no_single_offset(tmp_path: Path) -> None:
    meta = read_product(make_product_zip(tmp_path / "p.zip", offsets={0: -1000, 1: 0}))
    assert facts_for_context(meta)["metadata_offset"] is None


def test_absent_facts_stay_absent(tmp_path: Path) -> None:
    bare_main = "<root><PRODUCT_URI>x</PRODUCT_URI></root>"
    bare_tile = "<root></root>"
    meta = read_product(make_product_zip(tmp_path / "p.zip", main_xml=bare_main, tile_xml=bare_tile, bands={}))
    assert (meta.baseline, meta.processing_level, meta.boa_quantification_value) == (None, None, None)
    assert (meta.epsg, meta.cloudy_pixel_pct, meta.nodata_pixel_pct) == (None, None, None)
    assert meta.boa_add_offsets == {}
    facts = facts_for_context(meta)
    assert (facts["baseline"], facts["bands"], facts["metadata_offset"]) == (None, [], None)


def test_a_default_namespace_does_not_hide_the_tags(tmp_path: Path) -> None:
    namespaced = MAIN_XML.format(uri=SAFE, baseline="05.12", offsets="").replace(
        "<n1:Level-2A_User_Product ", '<n1:Level-2A_User_Product xmlns="urn:x" '
    )
    assert read_product(make_product_zip(tmp_path / "p.zip", main_xml=namespaced)).baseline == "05.12"


@pytest.mark.parametrize("crs", ["EPSG:32618", "EPSG:32719"])
def test_the_epsg_code_is_read(tmp_path: Path, crs: str) -> None:
    assert read_product(make_product_zip(tmp_path / "p.zip", crs=crs)).epsg == int(crs.split(":")[1])


@pytest.mark.parametrize("crs", ["", "UTM18", "EPSG:abc"])
def test_an_unreadable_epsg_is_absent_not_guessed(tmp_path: Path, crs: str) -> None:
    assert read_product(make_product_zip(tmp_path / "p.zip", crs=crs)).epsg is None


@pytest.mark.parametrize(("field", "value"), [("nodata", "120"), ("nodata", "-1"), ("cloudy", "abc")])
def test_impossible_or_garbled_percentages_are_refused(tmp_path: Path, field: str, value: str) -> None:
    with pytest.raises(ContractError):
        read_product(make_product_zip(tmp_path / "p.zip", **{field: value}))


def test_two_values_for_the_same_band_are_refused(tmp_path: Path) -> None:
    conflicting = MAIN_XML.format(
        uri=SAFE,
        baseline="05.11",
        offsets='<BOA_ADD_OFFSET band_id="1">-1000</BOA_ADD_OFFSET><BOA_ADD_OFFSET band_id="1">0</BOA_ADD_OFFSET>',
    )
    with pytest.raises(ContractError, match="two different"):
        read_product(make_product_zip(tmp_path / "p.zip", main_xml=conflicting))


@pytest.mark.parametrize(
    "entry",
    [
        '<BOA_ADD_OFFSET band_id="x">-1000</BOA_ADD_OFFSET>',
        '<BOA_ADD_OFFSET band_id="1">lots</BOA_ADD_OFFSET>',
        "<BOA_ADD_OFFSET>-1000</BOA_ADD_OFFSET>",
    ],
)
def test_a_malformed_offset_is_refused(tmp_path: Path, entry: str) -> None:
    main = MAIN_XML.format(uri=SAFE, baseline="05.11", offsets=entry)
    with pytest.raises(ContractError, match="BOA_ADD_OFFSET"):
        read_product(make_product_zip(tmp_path / "p.zip", main_xml=main))


def test_a_garbled_quantification_value_is_refused(tmp_path: Path) -> None:
    main = MAIN_XML.format(uri=SAFE, baseline="05.11", offsets="").replace(">10000<", ">lots<")
    with pytest.raises(ContractError, match="BOA_QUANTIFICATION_VALUE"):
        read_product(make_product_zip(tmp_path / "p.zip", main_xml=main))


@pytest.mark.parametrize(
    "payload", ['<!DOCTYPE x [<!ENTITY a "b">]><r>&a;</r>', "<!doctype r><r/>", '<r><!ENTITY e "x"></r>']
)
def test_xml_with_a_dtd_or_an_entity_is_refused(tmp_path: Path, payload: str) -> None:
    with pytest.raises(ContractError, match="DTD"):
        read_product(make_product_zip(tmp_path / "p.zip", main_xml=payload))


def test_broken_xml_is_a_contract_error(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="not valid XML"):
        read_product(make_product_zip(tmp_path / "p.zip", tile_xml="<unclosed>"))


def test_an_oversized_metadata_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="larger than"):
        read_product(make_product_zip(tmp_path / "p.zip", main_xml="<r>" + "x" * 5_000_001 + "</r>"))


def test_a_file_that_is_not_a_zip_is_refused(tmp_path: Path) -> None:
    (tmp_path / "p.zip").write_bytes(b"not a zip")
    with pytest.raises(ContractError, match="not a valid zip"):
        read_product(tmp_path / "p.zip")


def test_an_archive_without_the_metadata_is_not_a_product(tmp_path: Path) -> None:
    path = tmp_path / "p.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(ContractError, match="MTD_MSIL2A.xml"):
        read_product(path)


def test_a_product_with_two_granules_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="more than one MTD_TL.xml"):
        read_product(make_product_zip(tmp_path / "p.zip", granules=2))


def test_a_flat_archive_layout_is_also_accepted(tmp_path: Path) -> None:
    path = tmp_path / "p.zip"
    main = MAIN_XML.format(uri=SAFE, baseline="05.11", offsets="")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("MTD_MSIL2A.xml", main)
        z.writestr("GRANULE/L2A_T/MTD_TL.xml", "<r/>")
    assert read_product(path).baseline == "05.11"
