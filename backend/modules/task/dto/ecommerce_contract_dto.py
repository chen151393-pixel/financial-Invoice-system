"""单任务无需版本，供应商合并范围必须和已查看的详情一致。"""

from pydantic import Field

from backend.core.dto import StrictModel


class ContractScope(StrictModel):
    grouped: bool = False
    completed: bool = False
    scopeRevision: str = Field(default="", pattern=r"^([0-9a-f]{64})?$")


class ContractDownload(ContractScope):
    previewSha256: str = Field(default="", pattern=r"^([0-9a-f]{64})?$")
