"""电商合同预览，返回工作表内容、内嵌印章和文件摘要。"""

from backend.core.dto import StrictModel


class ContractCell(StrictModel):
    text: str
    colSpan: int
    rowSpan: int


class ContractStampImage(StrictModel):
    """image 为 data URL；row/cell 是 rows 中的位置，偏移与尺寸单位为像素。"""

    image: str
    row: int
    cell: int
    left: int
    top: int
    width: int
    height: int


class ContractPreview(StrictModel):
    filename: str
    sha256: str
    hasStamp: bool
    rows: list[list[ContractCell]]
    stamp: ContractStampImage | None = None
