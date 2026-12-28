"""只读本模块生成的八列合同，原样提取文本、合并区域及内嵌印章，避免重复维护条款和版式。"""

from base64 import b64encode
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .contract_excel_mapper import DRAWING, STAMP_IMAGE, D, S
from .contract_layout_mapper import A

EMU_PER_PIXEL = 9525


def _text(cell, strings):
    if cell.get("t") == "inlineStr":
        return "".join(cell.itertext())
    value = cell.findtext(f"{{{S}}}v", "")
    return strings[int(value)] if cell.get("t") == "s" else value


def _position(address):
    return int(address[1:]), ord(address[0]) - ord("A")


def _stamp(archive, hidden):
    """印章所在单元格、偏移和尺寸均取自文件锚点；无章合同没有绘图部件，返回空。"""
    if DRAWING not in archive.namelist():
        return None
    drawing = ET.fromstring(archive.read(DRAWING))
    marker = drawing.find(f".//{{{D}}}from")
    extent = drawing.find(f".//{{{A}}}xfrm/{{{A}}}ext")
    row, column, top, left = (
        int(marker.findtext(f"{{{D}}}{name}")) for name in ("row", "col", "rowOff", "colOff")
    )
    return {
        "image": "data:image/png;base64," + b64encode(archive.read(STAMP_IMAGE)).decode(),
        "row": row,
        # 合并区域会隐藏部分单元格，换算为该行实际返回的单元格序号
        "cell": sum((row + 1, index) not in hidden for index in range(column)),
        "left": left // EMU_PER_PIXEL,
        "top": top // EMU_PER_PIXEL,
        "width": int(extent.get("cx")) // EMU_PER_PIXEL,
        "height": int(extent.get("cy")) // EMU_PER_PIXEL,
    }


def preview(content):
    """返回 {rows, stamp}；与下载读取同一份文件，印章内容和位置不另行计算。"""
    with ZipFile(BytesIO(content)) as archive:
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [
                "".join(node.itertext()) for node in ET.fromstring(archive.read("xl/sharedStrings.xml"))
            ]
        spans, hidden = {}, set()
        for merge in sheet.iter(f"{{{S}}}mergeCell"):
            start, end = map(_position, merge.get("ref").split(":"))
            spans[start] = (end[0] - start[0] + 1, end[1] - start[1] + 1)
            hidden.update(
                (i, j)
                for i in range(start[0], end[0] + 1)
                for j in range(start[1], end[1] + 1)
                if (i, j) != start
            )
        stamp = _stamp(archive, hidden)
    values = {_position(cell.get("r")): _text(cell, strings) for cell in sheet.iter(f"{{{S}}}c")}
    last = max(i for (i, _), value in values.items() if value)
    rows = []
    for i in range(1, last + 1):
        cells = []
        for j in range(8):
            if (i, j) in hidden:
                continue
            height, width = spans.get((i, j), (1, 1))
            cells.append({"text": values.get((i, j), ""), "rowSpan": height, "colSpan": width})
        rows.append(cells)
    return {"rows": rows, "stamp": stamp}
