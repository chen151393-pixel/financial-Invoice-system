"""原生 XLSX 模板保真、确定性、型号归属及其他公司印章隔离。"""

from copy import copy
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from backend.core.errors import ApiError
from backend.modules.source.mapper.contract_excel_mapper import ROOT, render
from backend.modules.source.policy.contract_excel_policy import view
from backend.modules.source.service.contract_service import SubpoContractSource
from backend.tests.source.test_contract_excel import connection, workbook
from backend.tests.source.test_contract_excel import raw as raw
from PIL import Image


def test_native_styles_print_settings_terms_and_embedded_stamp_are_preserved(raw):
    content = render(view(raw))
    with ZipFile(ROOT / "subpo_contract.xlsx") as template, ZipFile(BytesIO(content)) as result:
        for part in template.namelist():
            if part not in {"xl/worksheets/sheet1.xml", "xl/drawings/drawing1.xml"}:
                assert result.read(part) == template.read(part)
            assert result.getinfo(part).date_time == template.getinfo(part).date_time
    sheet = workbook(content).active
    original = workbook((ROOT / "subpo_contract.xlsx").read_bytes()).active
    assert copy(sheet["A1"].font) == copy(original["A1"].font)
    assert copy(sheet["A2"].font) == copy(original["A2"].font)
    assert sheet.page_setup == original.page_setup and sheet.page_margins == original.page_margins
    assert sheet.column_dimensions["B"].width == original.column_dimensions["B"].width
    assert sheet["A5"]._style == sheet["A6"]._style == original["A5"]._style
    assert "B7:G7" in sheet.merged_cells and "A11:A12" in sheet.merged_cells
    assert "A16:A20" in sheet.merged_cells
    assert "3个大货样" in sheet["B9"].value
    assert "供方信息和价格" in sheet["B12"].value and "供应商<&>" in sheet["B12"].value
    assert sheet["B15"].value == "款到发货。"
    assert sheet["B23"].value == view(raw)["buyerAddress"] and sheet["B24"].value == "陈慧莉"
    assert sheet["G28"].value == sheet["B28"].value == "2026-08-13"
    assert len(sheet._images) == 1 and sheet._images[0].anchor._from.row == 21


def test_repeated_generation_has_identical_bytes_and_no_stale_sample_data(raw):
    fields = view(raw)
    first = render(fields)
    assert first == render(fields)
    with ZipFile(BytesIO(first)) as result:
        xml = result.read("xl/worksheets/sheet1.xml")
        assert not any(value.encode() in xml for value in ["1671", "广州吉辉", "51840", "2026-11-06"])
        root = ET.fromstring(xml)
        numeric = root.find(".//{*}c[@r='H7']")
        assert numeric.get("t") == "n" and numeric.find("{*}v").text == "66.00"
    template = workbook((ROOT / "subpo_contract.xlsx").read_bytes()).active
    assert template["H5"].value == "" and template["G21"].value == ""


def test_models_are_scoped_to_goods_identity_and_unknown_models_are_not_guessed(raw):
    for row in raw["lines"]:
        row["item_id"] = "1270"
    raw["units"][0].update(item_id="1270", specification="正确型号")
    raw["units"].append(
        {"id": "12", "name": "商品甲<&>", "unit": "台", "item_id": "1271", "specification": "其他商品型号"}
    )
    assert view(raw)["itemArr"][0]["specification"] == "正确型号"
    raw["units"].append(
        {"id": "13", "name": "商品甲<&>", "unit": "台", "item_id": "1270", "specification": "冲突型号"}
    )
    assert view(raw)["itemArr"][0]["specification"] == ""


def test_long_addresses_and_sender_wrap_and_image_extent_does_not_change(raw):
    raw["parent"]["billAddress"] = "第一行地址<br>第二行地址<BR/>第三行"
    raw["head"]["custrecord_swc_subpo_vendor"]["refName"] = "较长供应商名称" * 4
    fields = view(raw)
    assert fields["Address"] == "第一行地址\n第二行地址\n第三行"
    content = render(fields)
    sheet = workbook(content).active
    assert sheet["G23"].value == fields["Address"] and sheet["G23"].alignment.wrapText
    assert sheet.row_dimensions[23].height >= 42.75
    assert sheet["B12"].alignment.wrapText and "较长供应商名称" in sheet["B12"].value
    with ZipFile(BytesIO(content)) as result, ZipFile(ROOT / "subpo_contract.xlsx") as template:
        drawing = ET.fromstring(result.read("xl/drawings/drawing1.xml"))
        baseline = ET.fromstring(template.read("xl/drawings/drawing1.xml"))
        assert drawing.find(".//{*}ext").attrib == baseline.find(".//{*}ext").attrib


@pytest.mark.parametrize("company", ["上海毅鑫实业有限公司", "上海绎视数码科技有限公司"])
def test_other_company_embeds_its_own_validated_stamp_without_forwarding_token(raw, company):
    raw["parent"]["class"]["refName"] = company
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, format="PNG")
    raw["image"] = buffer.getvalue()
    ns, calls = connection(raw)
    try:
        result = SubpoContractSource(ns).download("SUB-1", "供应商<&>", "CD870")
        with ZipFile(BytesIO(result["content"])) as package:
            assert package.read("xl/media/image1.png") == raw["image"]
        assert workbook(result["content"]).active["A1"].value == company
        assert len(calls) == 7 and "Authorization" not in calls[-1].headers
    finally:
        ns.close()


@pytest.mark.parametrize("failure", ["bad_image", "too_large", "redirect"])
def test_other_company_cannot_fall_back_to_yise_stamp_when_download_fails(raw, failure):
    raw["parent"]["class"]["refName"] = "上海毅鑫实业有限公司"
    if failure == "bad_image":
        raw["image"] = b"not a PNG"
    elif failure == "too_large":
        raw["image"] = b"x" * (2 * 1024 * 1024 + 1)
    else:
        raw["image_status"] = 302
    ns, calls = connection(raw)
    try:
        with pytest.raises(ApiError, match="印章"):
            SubpoContractSource(ns).download("SUB-1", "供应商<&>", "CD870")
        assert len(calls) == 7
    finally:
        ns.close()
