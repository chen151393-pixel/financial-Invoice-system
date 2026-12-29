"""自动归档处理列表的查询条件。"""

from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel


class InvoiceArchiveQuery(StrictModel):
    state: Literal["failed", "retrying", "waiting"] = Field(
        default="failed", description="failed 须人工处理、retrying 等待重试、waiting 尚未处理"
    )
    page: int = Field(default=1, ge=1, le=100000, strict=False)
    pageSize: int = Field(default=20, ge=1, le=50, strict=False)
