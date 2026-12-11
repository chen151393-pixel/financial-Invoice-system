"""海关回执请求：导入原文件（base64）、列表条件与重新匹配范围。"""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from backend.core.dto import StrictModel
from backend.core.search_terms import SearchText


class CustomsImportRequest(StrictModel):
    titleId: str = Field(default="", max_length=32)
    filename: str = Field(min_length=1, max_length=255)
    # 请求体由专用上传入口限量；解码后由 Service 返回明确的容量错误。
    content: str = Field(min_length=1)


class CustomsReceiptQuery(StrictModel):
    contractNo: SearchText = ""
    titleId: str = Field(default="", max_length=32)
    # 出口报关单号，多条用逗号、分号或换行分隔，部分匹配
    declarationNo: SearchText = ""
    exactDeclarationNo: str = Field(default="", max_length=120)
    name: str = Field(default="", max_length=120)
    consignee: str = Field(default="", max_length=120)
    exportFrom: date | None = Field(default=None, strict=False)
    exportTo: date | None = Field(default=None, strict=False)
    # matched 含拆行一致；ns_missing 含 NS 报关单重号
    status: Literal["all", "matched", "different", "ns_missing", "approved"] = "all"
    # 业务归属筛选：all 不过滤；trade/ecommerce 按实时来源归属过滤
    businessLine: Literal["all", "trade", "ecommerce"] = "all"
    # 差异类型，与 status 同时生效；空为不限。一张回执可同时属于多类
    difference: Literal["", "quantity_mismatch", "unit_mismatch", "total_mismatch", "line_missing"] = ""
    page: int = Field(default=1, ge=1, le=100000)
    pageSize: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def valid_dates(self):
        if self.exportFrom and self.exportTo and self.exportFrom > self.exportTo:
            raise ValueError("出口日期开始不能晚于结束")
        return self


class CustomsRematchRequest(StrictModel):
    # 为空时重新匹配全部回执；给出时只匹配这些回执（最多一页）
    ids: list[int] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def valid_ids(self):
        if any(value < 1 for value in self.ids) or len(set(self.ids)) != len(self.ids):
            raise ValueError("回执 ID 须为不重复的正整数")
        return self


class CustomsApproveItem(StrictModel):
    id: int = Field(ge=1)
    token: str = Field(pattern=r"^[a-f0-9]{64}$")


class CustomsApproveRequest(StrictModel):
    items: list[CustomsApproveItem] = Field(min_length=1, max_length=50)
    method: Literal["auto", "manual"] = "manual"
    note: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("回执 ID 不能重复")
        return self
