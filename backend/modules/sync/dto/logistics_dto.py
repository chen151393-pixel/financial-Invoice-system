"""物流查询与计划：默认全量，可按实际装柜日期限制范围。"""

from datetime import date
from typing import Literal

from pydantic import Field, field_validator, model_validator

from backend.core.dto import StrictModel

from ..policy.logistics_policy import DEFAULT_TIME
from .ns_run_dto import UUID
from .schedule_dto import DailySchedule


class LogisticsPull(StrictModel):
    requestId: str = Field(pattern=UUID)
    containerNo: str = Field(default="", max_length=190)
    limit: int = Field(default=20, ge=1, le=100)
    startDate: str | None = None
    endDate: str | None = None

    @field_validator("containerNo")
    @classmethod
    def trim_container(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def loading_dates(self):
        if (self.startDate is None) != (self.endDate is None):
            raise ValueError("实际装柜日期须同时填写开始和结束日期")
        if self.startDate is not None:
            for value in (self.startDate, self.endDate):
                if not value or len(value) != 10 or date.fromisoformat(value).isoformat() != value:
                    raise ValueError("实际装柜日期须为 YYYY-MM-DD")
            if self.startDate > self.endDate:
                raise ValueError("实际装柜开始日期不能晚于结束日期")
        return self


class LogisticsPlan(StrictModel):
    revision: int = Field(ge=0)
    enabled: bool
    times: list[str] = Field(default_factory=lambda: [DEFAULT_TIME], min_length=1, max_length=8)
    lookbackDays: int | None = Field(default=None, ge=1, le=366)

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
