"""飞书组织预览、范围确认与成员查询请求。"""

from typing import Literal

from pydantic import Field, model_validator

from backend.core.dto import StrictModel

from .user_business_dto import UserBusinessSave


class DirectorySelection(StrictModel):
    departmentIds: list[str] = Field(default_factory=list, max_length=500)
    userIds: list[str] = Field(default_factory=list, max_length=5000)


class DirectoryMemberQuery(DirectorySelection):
    departmentId: str = Field(max_length=64)
    query: str = Field(default="", max_length=100)
    page: int = Field(default=1, ge=1)


class UserAccessSave(StrictModel):
    roles: list[str] = Field(max_length=10)
    customRoles: bool
    enabled: bool
    # 旧客户端一个版本兼容；新页面必须提交预览返回的版本。
    version: str | None = Field(default=None, min_length=64, max_length=64)
    # 旧客户端不提交时保持原业务分工；新页面随角色与状态一起保存。
    business: UserBusinessSave | None = None
    accessLines: list[Literal["ecommerce", "trade"]] | None = Field(default=None, max_length=2)
    accessRevision: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def valid_access(self):
        if self.accessLines is not None:
            if self.version is None or self.accessRevision is None:
                raise ValueError("请先读取当前成员权限及版本")
            if len(set(self.accessLines)) != len(self.accessLines):
                raise ValueError("业务访问范围不能重复")
        return self
