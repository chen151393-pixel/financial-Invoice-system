"""回签合同批量上传请求，可携带任务范围和人工指定的子采购单号。"""

from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints

from backend.core.dto import StrictModel

from .upload_scope_dto import TaskUploadScope


class SignedFile(StrictModel):
    filename: str = Field(min_length=1, max_length=255)
    # 10 MB 文件的 base64 长度上限
    content: str = Field(min_length=1, max_length=13_981_016)
    orderNo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)] = ""


class SignedContractUpload(StrictModel):
    taskScope: TaskUploadScope | None = None
    files: list[SignedFile] = Field(min_length=1, max_length=20)


class SignedContractRevoke(StrictModel):
    requestId: UUID = Field(strict=False)
    contractId: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
