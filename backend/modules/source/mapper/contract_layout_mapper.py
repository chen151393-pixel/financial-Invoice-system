"""合同文字换行与图片锚点的版面换算，不处理业务数据或金额。"""

from decimal import Decimal
from math import ceil
from unicodedata import east_asian_width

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
