"""只读本模块生成的八列合同，原样提取文本、数值及合并区域，避免重复维护条款。"""

from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .contract_excel_mapper import S


def _text(cell, strings):
    if cell.get("t") == "inlineStr":
        return "".join(cell.itertext())
    value = cell.findtext(f"{{{S}}}v", "")
    return strings[int(value)] if cell.get("t") == "s" else value


def _position(address):
    return int(address[1:]), ord(address[0]) - ord("A")


def preview_rows(content):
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
    return rows
