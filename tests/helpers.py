import zipfile

from lots_twin.domain.models import Context
from lots_twin.pipeline.cases import clean_facts


def ctx(**overrides: object) -> Context:
    """A clean scene with some facts changed. None means the fact is absent."""
    return Context(**{**clean_facts(), **overrides})  # type: ignore[arg-type]


MAIN_XML = """<?xml version="1.0" encoding="UTF-8"?>
<n1:Level-2A_User_Product xmlns:n1="https://psd-15.sentinel2.eo.esa.int/PSD/User_Product_Level-2A.xsd">
<n1:General_Info><Product_Info>
<PRODUCT_URI>{uri}</PRODUCT_URI><PROCESSING_LEVEL>Level-2A</PROCESSING_LEVEL><PRODUCT_TYPE>S2MSI2A</PRODUCT_TYPE>
<PROCESSING_BASELINE>{baseline}</PROCESSING_BASELINE></Product_Info>
<Product_Image_Characteristics>
<QUANTIFICATION_VALUES_LIST>
<BOA_QUANTIFICATION_VALUE unit="none">10000</BOA_QUANTIFICATION_VALUE>
</QUANTIFICATION_VALUES_LIST>
<BOA_ADD_OFFSET_VALUES_LIST>{offsets}</BOA_ADD_OFFSET_VALUES_LIST>
</Product_Image_Characteristics></n1:General_Info></n1:Level-2A_User_Product>"""

TILE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<n1:Level-2A_Tile_ID xmlns:n1="https://psd-15.sentinel2.eo.esa.int/PSD/S2_PDI_Level-2A_Tile_Metadata.xsd">
<Geometric_Info><Tile_Geocoding><HORIZONTAL_CS_CODE>{crs}</HORIZONTAL_CS_CODE></Tile_Geocoding></Geometric_Info>
<n1:Quality_Indicators_Info><Image_Content_QI>
<CLOUDY_PIXEL_PERCENTAGE>{cloudy}</CLOUDY_PIXEL_PERCENTAGE><NODATA_PIXEL_PERCENTAGE>{nodata}</NODATA_PIXEL_PERCENTAGE>
<SATURATED_DEFECTIVE_PIXEL_PERCENTAGE>0.000000</SATURATED_DEFECTIVE_PIXEL_PERCENTAGE>
</Image_Content_QI></n1:Quality_Indicators_Info></n1:Level-2A_Tile_ID>"""

SAFE = "S2B_MSIL2A_20251226T153629_N0511_R068_T18PWT_20251226T204954.SAFE"
GRANULE = f"{SAFE}/GRANULE/L2A_T18PWT_A045997_20251226T153624"
DEFAULT_BANDS = {"10": ["B02", "B03", "B04", "B08", "TCI"], "20": ["B05", "SCL"], "60": ["B01", "SCL"]}


def make_product_zip(
    path,
    *,
    baseline="05.11",
    offsets=None,
    crs="EPSG:32618",
    cloudy="0.172018",
    nodata="41.444355",
    bands=None,
    main_xml=None,
    tile_xml=None,
    granules=1,
):
    """A small Sentinel-2-shaped zip (metadata files and empty image files) for tests."""
    offsets = dict.fromkeys(range(13), -1000) if offsets is None else offsets
    offsets_xml = "".join(f'<BOA_ADD_OFFSET band_id="{b}">{v}</BOA_ADD_OFFSET>' for b, v in offsets.items())
    main = main_xml or MAIN_XML.format(uri=SAFE, baseline=baseline, offsets=offsets_xml)
    tile = tile_xml or TILE_XML.format(crs=crs, cloudy=cloudy, nodata=nodata)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{SAFE}/MTD_MSIL2A.xml", main)
        for g in range(granules):
            granule = GRANULE if g == 0 else GRANULE.replace("A045997", f"A04599{g}")
            z.writestr(f"{granule}/MTD_TL.xml", tile)
            for res, names in (DEFAULT_BANDS if bands is None else bands).items():
                for band in names:
                    z.writestr(f"{granule}/IMG_DATA/R{res}m/T18PWT_20251226T153629_{band}_{res}m.jp2", b"")
    return path
