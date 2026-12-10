"""供应商统一采购配置：只接受真实身份、版本及用户输入。"""

from datetime import date
from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel

from .supplier_group_dto import WecomId


class ConfigurationOwner(StrictModel):
    revision: int = Field(ge=0)
    memberId: int = Field(ge=1)
    effectiveDate: date = Field(strict=False)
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
    # 供应商级仅一个负责人；列表结构保留以便前端兼容扩展。
    ownerChanges: list[ConfigurationOwner] = Field(default_factory=list, max_length=1)


class ConfigurationSave(ConfigurationChange):
    previewToken: str = Field(pattern=r"^[0-9a-f]{64}$")
