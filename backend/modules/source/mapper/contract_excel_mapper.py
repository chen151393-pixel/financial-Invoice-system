"""填充用户 XLSX 底板；保留样式、图片和打印设置，固定 ZIP 元数据保证重试摘要稳定。"""

from copy import deepcopy
from io import BytesIO
from pathlib import Path
from xml.dom import minidom
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .contract_layout_mapper import fit_row, fit_stamp, move_drawing, row_heights, single_line_address
from .contract_stamp_mapper import transparent_stamp

ROOT = Path(__file__).resolve().parent.parent / "templates"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
D = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
TEMPLATE_STAMP_TITLE = "上海绎色数码科技有限公司"
DRAWING = "xl/drawings/drawing1.xml"
STAMP_IMAGE = "xl/media/image1.png"
DRAWING_PARTS = {
    DRAWING,
    STAMP_IMAGE,
    "xl/drawings/_rels/drawing1.xml.rels",
    "xl/worksheets/_rels/sheet1.xml.rels",
}
ET.register_namespace("", S)
ET.register_namespace("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")
ET.register_namespace("xdr", D)
ET.register_namespace("a", "http://schemas.openxmlformats.org/drawingml/2006/main")


def cell_value(cell, value, *, numeric=False):
    """文本显式存为 inlineStr，包含等号的商品名也不能成为公式。"""
    for child in list(cell):
        cell.remove(child)
    cell.set("t", "n" if numeric else "inlineStr")
    if numeric:
        ET.SubElement(cell, f"{{{S}}}v").text = str(value)
    else:
        node = ET.SubElement(ET.SubElement(cell, f"{{{S}}}is"), f"{{{S}}}t")
        node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        node.text = str(value or "")


def shifted(address, extra):
    letters = address.rstrip("0123456789")
    row = int(address[len(letters) :])
    return letters + str(row + extra if row >= 6 else row)


def render(view, stamp=None, *, use_template_stamp=True, ecommerce=False):
    """每份合同独立输出，增加明细时顺延条款、合并区域和签章锚点。"""
    buffer = BytesIO()
    with ZipFile(ROOT / "subpo_contract.xlsx") as source:
        sheet = ET.fromstring(source.read("xl/worksheets/sheet1.xml"))
        rows = sheet.find(f"{{{S}}}sheetData")
        before_heights = row_heights(rows)
        extra = len(view["itemArr"]) - 1
        detail = deepcopy(next(row for row in rows if row.get("r") == "5"))
        for row in rows:
            index = int(row.get("r"))
            if index >= 6:
                row.set("r", str(index + extra))
                for cell in row:
                    cell.set("r", shifted(cell.get("r"), extra))
        for index in range(1, extra + 1):
            row = deepcopy(detail)
            row.set("r", str(5 + index))
            for cell in row:
                cell.set("r", cell.get("r").rstrip("0123456789") + str(5 + index))
            rows.insert(4 + index, row)
        for merge in sheet.findall(f"{{{S}}}mergeCells/{{{S}}}mergeCell"):
            ref = merge.get("ref")
            if ecommerce and ref == "B22:D22":
                ref = "B22:E22"
            merge.set("ref", ":".join(shifted(part, extra) for part in ref.split(":")))
        sheet.find(f"{{{S}}}dimension").set("ref", f"A1:H{44 + extra}")
        cells = {cell.get("r"): cell for row in rows for cell in row}

        def put(address, value, numeric=False):
            cell_value(cells[shifted(address, extra)], value, numeric=numeric)

        for address, key in {
            "A1": "company",
            "B3": "soNum",
            "B6": "totalAmountChinese",
            "B7": "duedate",
            "D7": "week",
            "B21": "company",
            "G21": "vendorNum",
            "G22": "Address",
            "G23": "contacts",
            "G24": "phone",
            "G25": "fax",
            "B27": "trandate",
            "G27": "trandate",
        }.items():
            put(address, view[key])
        if ecommerce:
            # 沿用底板八列及首行两个合并区域，按电商样式排列三组抬头字段。
            for address, value in {
                "D3": "订单编号：",
                "E3": view["purchaseNumber"],
                "G3": "签订日期：",
                "H3": view["trandate"],
                "G26": "",
            }.items():
                put(address, value)
        else:
            put("E3", view["gongfdm"])
            put("H3", view["purchaseNumber"])
        put("H6", view["totalAmount"], True)
        put("B11", "2、发件人：")
        put("C11", view["vendorNum"])
        put("D11", "，随货不能附带任何含有供方信息和价格的出货单据。")
        for address, key in {
            "B22": "buyerAddress",
            "B23": "buyerContact",
            "B24": "buyerPhone",
            "B25": "buyerFax",
        }.items():
            put(address, view[key])
        for index, item in enumerate(view["itemArr"], 5):
            for column, key in {
                "A": "number",
                "B": "declareName",
                "C": "specification",
                "D": "packaging",
                "E": "quantity",
                "F": "unit",
                "G": "unitPrice",
                "H": "amount",
            }.items():
                cell_value(cells[f"{column}{index}"], item[key], numeric=column in {"A", "E", "G", "H"})
        indexed_rows = {int(row.get("r")): row for row in rows}
        for index, item in enumerate(view["itemArr"], 5):
            fit_row(
                indexed_rows[index],
                [(item["declareName"], 14), (item["specification"], 10), (item["packaging"], 10)],
            )
        fit_row(indexed_rows[3], [(view["purchaseNumber"], 19), (view["soNum"], 25)])
        stamped = stamp is not None or (use_template_stamp and view["company"] == TEMPLATE_STAMP_TITLE)
        replacements = {}
        if ecommerce:
            address = cells[shifted("B22", extra)]
            replacements["xl/styles.xml"] = single_line_address(source.read("xl/styles.xml"), address)
        if stamped:
            drawing = ET.fromstring(source.read(DRAWING))
            move_drawing(drawing, before_heights, row_heights(rows), extra)
            if stamp is not None:
                stamp = transparent_stamp(stamp)
                fit_stamp(drawing, stamp)
                replacements[STAMP_IMAGE] = stamp
            replacements[DRAWING] = ET.tostring(drawing, encoding="utf-8", xml_declaration=True)
        else:
            sheet.remove(sheet.find(f"{{{S}}}drawing"))
            # 保留内容类型表的默认命名空间，兼容严格校验 XLSX 包的读取器。
            with minidom.parseString(source.read("[Content_Types].xml")) as types:
                for node in types.getElementsByTagName("Override"):
                    if node.getAttribute("PartName") == f"/{DRAWING}":
                        types.documentElement.removeChild(node)
                        break
                replacements["[Content_Types].xml"] = types.toxml(encoding="UTF-8")
        replacements["xl/worksheets/sheet1.xml"] = ET.tostring(sheet, encoding="utf-8", xml_declaration=True)
        with ZipFile(buffer, "w") as result:
            for entry in source.infolist():
                if not stamped and entry.filename in DRAWING_PARTS:
                    continue
                result.writestr(entry, replacements.get(entry.filename, source.read(entry.filename)))
    return buffer.getvalue()
