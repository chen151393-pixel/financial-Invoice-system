"""开票任务列表查询。"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from backend.core.dto import StrictModel


class TaskScopeQuery(StrictModel):
    """工作台下钻与任务查询共用的报关单范围。"""

    # 业务状态按报关单汇总（报关单下当前任务中最慢的阶段）；空为不限
    stage: Literal["", "notify", "invoicing", "documents", "completed"] = ""
    # 报关单创建日期（NS 创建时间的中国日期），须成对填写
    createdFrom: date | None = Field(default=None, strict=False)
    createdTo: date | None = Field(default=None, strict=False)

    @model_validator(mode="after")
    def valid_dates(self):
        if bool(self.createdFrom) != bool(self.createdTo):
            raise ValueError("请同时填写报关单创建开始日期与结束日期")
        if self.createdFrom and self.createdFrom > self.createdTo:
            raise ValueError("开始日期不能晚于结束日期")
        return self


class TaskListQuery(TaskScopeQuery):
    keyword: str = Field(default="", max_length=120)
    account: str = Field(default="", max_length=100, pattern=r"^[a-zA-Z0-9_-]*$")
    supplierId: str = Field(default="", max_length=20, pattern=r"^([1-9][0-9]*)?$")
    groupBy: Literal["supplier", "declaration"] = "supplier"
    status: Literal["current", "superseded", "all"] = "current"
    page: int = Field(default=1, ge=1, le=100000)
    pageSize: int = Field(default=20, ge=1, le=50)


class TaskBoardQuery(TaskScopeQuery):
    """开票跟进：只看未被替代的任务；默认展示进行中的任务。

    stage 下钻且 node 为空时，包含该报关单范围内已完成的任务。

    上线后只同步 NS 正式环境，任务台不提供 NS 环境筛选。
    """

    businessLine: Literal["all", "trade", "ecommerce"] = "trade"
    keyword: str = Field(default="", max_length=120)
    groupBy: Literal["supplier", "declaration"] = "declaration"
    supplierName: str = Field(default="", max_length=120)
    companyName: str = Field(default="", max_length=500)
    declarationNo: str = Field(default="", max_length=150)
    containerNo: str = Field(default="", max_length=190)
    # 兼容旧查询链接及接口调用方。
    recordNo: str = Field(default="", max_length=120)
    purchaseOrderNo: str = Field(default="", max_length=120)
    supplierId: str = Field(default="", max_length=20, pattern=r"^([1-9][0-9]*)?$")
    node: Literal["", "documents", "notification", "invoices", "comparison", "completion", "done"] = ""
    page: int = Field(default=1, ge=1, le=100000)
    pageSize: int = Field(default=20, ge=1, le=50)

    @field_validator(
        "supplierName",
        "companyName",
        "declarationNo",
        "containerNo",
        "recordNo",
        "purchaseOrderNo",
        mode="before",
    )
    @classmethod
    def trim_search(cls, value):
        return value.strip() if isinstance(value, str) else value


class ClosureRequest(StrictModel):
    requestId: UUID = Field(strict=False)
    purchaseBasisId: str = Field(pattern=r"^[1-9][0-9]*$")
    ledgerSha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("reason")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("差异结束说明不能为空")
        return value.strip()
