"""供应商统一采购配置：只接受真实身份、版本及用户输入。"""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from backend.core.dto import StrictModel

from .supplier_group_dto import WecomId


class ConfigurationOwner(StrictModel):
    companyId: int = Field(ge=1)
    revision: int = Field(ge=0)
    memberId: int = Field(ge=1)
    effectiveDate: date = Field(strict=False)
    reason: str = Field(default="", max_length=300)


class ConfigurationChange(StrictModel):
    businessLine: Literal["trade", "ecommerce"] = "trade"
    supplierId: int = Field(ge=1)
    companyId: int | None = Field(default=None, ge=1)
    companyRevision: int | None = Field(default=None, ge=0)
    inheritedRevision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    notifyEnabled: bool
    notifyRevision: int = Field(ge=0)
    chatId: WecomId | None = None
    # 一个版本内兼容旧客户端；实际群启用状态由 Service 按通知开关确定。
    groupEnabled: bool | None = None
    groupRevision: int = Field(ge=0)
    ownerChanges: list[ConfigurationOwner] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def distinct_companies(self):
        if self.companyId is not None:
            if self.companyRevision is None:
                raise ValueError("采购抬头配置必须提交独立版本")
            if any(row.companyId != self.companyId for row in self.ownerChanges):
                raise ValueError("只能修改当前采购抬头的负责人")
        if len({row.companyId for row in self.ownerChanges}) != len(self.ownerChanges):
            raise ValueError("同一采购抬头不能重复提交")
        return self


class ConfigurationSave(ConfigurationChange):
    previewToken: str = Field(pattern=r"^[0-9a-f]{64}$")
