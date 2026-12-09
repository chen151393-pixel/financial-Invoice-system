"""物流查询与计划：接口只支持当前状态和柜号，不接受日期范围。"""

from typing import Literal

from pydantic import Field, field_validator

from backend.core.dto import StrictModel

from .ns_run_dto import UUID
from .schedule_dto import DailySchedule


class LogisticsPull(StrictModel):
    requestId: str = Field(pattern=UUID)
    containerNo: str = Field(default="", max_length=190)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("containerNo")
    @classmethod
    def trim_container(cls, value):
        return value.strip()


class LogisticsPlan(StrictModel):
    revision: int = Field(ge=0)
    enabled: bool
    times: list[str] = Field(min_length=1, max_length=8)

    daily_times = field_validator("times")(DailySchedule.daily_times.__func__)


class LogisticsCutoverConfirmation(StrictModel):
    requestId: str = Field(pattern=UUID)
    legacyDigest: str = Field(pattern=r"^[0-9a-f]{64}$")
    reviewed: Literal[True]
    reference: str = Field(min_length=1, max_length=500)

    @field_validator("reviewed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value):
        if value is not True:
            raise ValueError("须明确确认已完成人工核对")
        return value

    @field_validator("reference")
    @classmethod
    def nonblank_reference(cls, value):
        if not value.strip():
            raise ValueError("请填写旧来源映射人工审核的依据编号或说明")
        return value.strip()
