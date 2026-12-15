"""页面授权与成员权限预览请求。"""

from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel


class RolePagesSave(StrictModel):
    pages: list[str] = Field(max_length=12)
    revision: int = Field(ge=0)


class UserAccessPreview(StrictModel):
    roles: list[str] = Field(max_length=10)
    customRoles: bool
    accessLines: list[Literal["ecommerce", "trade"]] | None = Field(default=None, max_length=2)
