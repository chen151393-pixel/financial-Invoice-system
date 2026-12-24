"""发票文件批量上传请求，可携带任务范围和人工指定的发票号码。"""

from typing import Annotated

from pydantic import Field, StringConstraints

from backend.core.dto import StrictModel
from backend.modules.task.public import TaskUploadScope


class InvoiceFile(StrictModel):
    filename: str = Field(min_length=1, max_length=255)
    # 10 MB 文件的 base64 长度上限
    content: str = Field(min_length=1, max_length=13_981_016)
    invoiceNo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""


class InvoiceFileUpload(StrictModel):
    taskScope: TaskUploadScope | None = None
    files: list[InvoiceFile] = Field(min_length=1, max_length=20)
