"""供应商统一采购配置：只接受真实身份、版本及用户输入。"""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from backend.core.dto import StrictModel

from .supplier_group_dto import WecomId


class ConfigurationOwner(StrictModel):
    revision: int = Field(ge=0)
    memberId: int | None = Field(ge=1)
    purchaseTitle: str | None = Field(default=None, min_length=1, max_length=120)
    effectiveDate: date = Field(strict=False, ge=date(1900, 1, 1), le=date(9998, 12, 31))
    reason: str = Field(default="", max_length=300)


class ConfigurationChange(StrictModel):
    businessLine: Literal["trade", "ecommerce"] = "trade"
    supplierId: int = Field(ge=1)
    notifyEnabled: bool
    notifyRevision: int = Field(ge=0)
    chatId: WecomId | None = None
    # 一个版本内兼容旧客户端；实际群启用状态由 Service 按通知开关确定。
    groupEnabled: bool | None = None
    groupRevision: int = Field(ge=0)
    ownerChanges: list[ConfigurationOwner] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def distinct_owner_scopes(self):
        if len({row.purchaseTitle for row in self.ownerChanges}) != len(self.ownerChanges):
            raise ValueError("同一采购抬头负责人不能重复提交")
        if any(
            row.memberId is None and (not row.purchaseTitle or self.businessLine != "ecommerce")
            for row in self.ownerChanges
        ):
            raise ValueError("只有电商采购抬头可以取消独立分工")
        return self


class ConfigurationSave(ConfigurationChange):
    previewToken: str = Field(pattern=r"^[0-9a-f]{64}$")
