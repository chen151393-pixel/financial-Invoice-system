"""合同文字换行与图片锚点的版面换算，不处理业务数据或金额。"""

from decimal import Decimal
from io import BytesIO
from math import ceil
from unicodedata import east_asian_width
from xml.dom import minidom
from xml.etree import ElementTree as ET

from PIL import Image

from backend.core.errors import ApiError

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
D = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
EMU_PER_POINT = 12700


def row_heights(rows):
    return {int(row.get("r")) - 1: Decimal(row.get("ht", "14.25")) for row in rows}


def fit_row(row, texts):
    """沿用模板字号及列宽，只给动态长文本增加足够的行高。"""
    lines = max(
        (
            sum(
                max(1, ceil(sum(2 if east_asian_width(c) in {"W", "F"} else 1 for c in line) / width))
                for line in str(value).split("\n")
            )
            for value, width in texts
        ),
        default=1,
    )
    height = max(Decimal(row.get("ht", "14.25")), Decimal("14.25") * lines)
    # Excel 单行高度最多 409 磅；超长型号不能悄悄截掉后半部分。
    if height > 409:
        raise ApiError(409, "合同文字过长，超过模板单行可完整展示的范围，请核对商品型号或地址")
    row.set("ht", str(height))
    row.set("customHeight", "1")


def single_line_address(styles_xml, cell):
    """保留模板字体和兼容性命名空间，仅调整需方地址的字号及换行。"""
    with minidom.parseString(styles_xml) as styles:
        formats = styles.getElementsByTagNameNS(S, "cellXfs")[0]
        originals = formats.getElementsByTagNameNS(S, "xf")
        address_format = originals[int(cell.get("s", "0"))].cloneNode(deep=True)
        fonts = styles.getElementsByTagNameNS(S, "fonts")[0]
        original_fonts = fonts.getElementsByTagNameNS(S, "font")
        address_font = original_fonts[int(address_format.getAttribute("fontId"))].cloneNode(deep=True)
        address_font.getElementsByTagNameNS(S, "sz")[0].setAttribute("val", "9")
        address_format.setAttribute("fontId", str(len(original_fonts)))
        fonts.appendChild(address_font)
        fonts.setAttribute("count", str(len(original_fonts) + 1))
        address_format.getElementsByTagNameNS(S, "alignment")[0].setAttribute("wrapText", "0")
        cell.set("s", str(len(originals)))
        formats.appendChild(address_format)
        formats.setAttribute("count", str(len(originals) + 1))
        return styles.toxml(encoding="UTF-8")


def move_drawing(drawing, before, after, extra):
    """新增明细、长地址增高后，图片随签章区域移动但不被拉伸。"""
    for anchor in drawing.findall(f"{{{D}}}twoCellAnchor"):
        start, end = anchor.find(f"{{{D}}}from"), anchor.find(f"{{{D}}}to")
        first, last = int(start.find(f"{{{D}}}row").text), int(end.find(f"{{{D}}}row").text)
        distance = sum((before.get(i, Decimal("14.25")) for i in range(first, last)), Decimal(0))
        remaining = int(distance * EMU_PER_POINT) + int(end.find(f"{{{D}}}rowOff").text)
        new_first, new_last = first + extra, first + extra
        while remaining >= int(after.get(new_last, Decimal("14.25")) * EMU_PER_POINT):
            remaining -= int(after.get(new_last, Decimal("14.25")) * EMU_PER_POINT)
            new_last += 1
        start.find(f"{{{D}}}row").text = str(new_first)
        end.find(f"{{{D}}}row").text = str(new_last)
        end.find(f"{{{D}}}rowOff").text = str(remaining)
        old_top = sum((before.get(i, Decimal("14.25")) for i in range(first)), Decimal(0))
        new_top = sum((after.get(i, Decimal("14.25")) for i in range(new_first)), Decimal(0))
        for node in anchor.findall(f".//{{{A}}}off"):
            node.set("y", str(int(node.get("y")) + int((new_top - old_top) * EMU_PER_POINT)))


def fit_stamp(drawing, content):
    """替换印章按原图比例放入模板范围，使用明确尺寸的单单元格锚点避免行列拉伸。"""
    with Image.open(BytesIO(content)) as image:
        pixel_width, pixel_height = image.size
    for anchor in drawing.findall(f"{{{D}}}twoCellAnchor"):
        transform = anchor.find(f".//{{{A}}}xfrm")
        extent = transform.find(f"{{{A}}}ext")
        width, height = int(extent.get("cx")), int(extent.get("cy"))
        scale = min(Decimal(width) / pixel_width, Decimal(height) / pixel_height)
        fitted_width, fitted_height = int(scale * pixel_width), int(scale * pixel_height)
        offset_x, offset_y = (width - fitted_width) // 2, (height - fitted_height) // 2
        marker = anchor.find(f"{{{D}}}from")
        for name, offset in (("colOff", offset_x), ("rowOff", offset_y)):
            node = marker.find(f"{{{D}}}{name}")
            node.text = str(int(node.text) + offset)
        position = transform.find(f"{{{A}}}off")
        position.set("x", str(int(position.get("x")) + offset_x))
        position.set("y", str(int(position.get("y")) + offset_y))
        size = {"cx": str(fitted_width), "cy": str(fitted_height)}
        extent.attrib.update(size)
        anchor.tag = f"{{{D}}}oneCellAnchor"
        anchor.attrib.pop("editAs", None)
        anchor.remove(anchor.find(f"{{{D}}}to"))
        anchor.insert(1, ET.Element(f"{{{D}}}ext", size))
