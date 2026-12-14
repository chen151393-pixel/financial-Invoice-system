"""电商合同预览，只返回工作表内容和文件摘要。"""

from backend.core.dto import StrictModel


class ContractCell(StrictModel):
    text: str
    colSpan: int
    rowSpan: int


class ContractPreview(StrictModel):
    filename: str
    sha256: str
    hasStamp: bool
    rows: list[list[ContractCell]]
