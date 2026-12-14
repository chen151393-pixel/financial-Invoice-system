"""按列表组登记；成员由后端展开，客户端只提交组锚点和所见范围版本。"""

from datetime import date
from typing import Literal

from pydantic import Field, field_validator

from backend.core.dto import StrictModel

from .notification_dto import NotificationBatchRecord

SELECTION_LIMIT = 50


class NotificationGroupSelection(StrictModel):
    id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    scopeRevision: str = Field(pattern=r"^[0-9a-f]{64}$")
    memberIds: list[str] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def bounded_id(cls, value):
        if int(value) > 2**63 - 1:
            raise ValueError("任务组编号超出范围")
        return value

    @field_validator("memberIds")
    @classmethod
    def valid_member_ids(cls, value):
        if len(set(value)) != len(value) or any(
            not item.isascii()
            or not item.isdecimal()
            or len(item) > 19
            or str(int(item)) != item
            or not 0 < int(item) <= 2**63 - 1
            for item in value
        ):
            raise ValueError("登记成员编号无效")
        return value


class NotificationGroupBatchRecord(StrictModel):
    groupBy: Literal["supplier", "declaration"]
    # 按供应商为办理组，按报关单为组内独立任务。
    groups: list[NotificationGroupSelection] = Field(min_length=1, max_length=SELECTION_LIMIT)
    note: str = Field(default="", max_length=300)
    notifiedOn: date | None = None

    @field_validator("groups")
    @classmethod
    def unique_groups(cls, value):
        if len({item.id for item in value}) != len(value):
            raise ValueError("同一个任务组不能重复提交")
        return value

    @field_validator("notifiedOn", mode="before")
    @classmethod
    def parse_notified_on(cls, value):
        return NotificationBatchRecord.parse_notified_on(value)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value):
        return NotificationBatchRecord.strip_note(value)
