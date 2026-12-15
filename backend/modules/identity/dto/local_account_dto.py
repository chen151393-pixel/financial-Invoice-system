"""独立账号生命周期请求。"""

from typing import Literal

from pydantic import Field, field_validator

from backend.core.dto import StrictModel


class CreateLocalAccount(StrictModel):
    username: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9._-]{2,47}$")
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=40)
    accessLines: list[Literal["trade", "ecommerce"]] = Field(default_factory=list, max_length=2)

    @field_validator("name")
    @classmethod
    def check_name(cls, value):
        if not value.strip() or not value.isprintable():
            raise ValueError("请输入有效的显示姓名")
        return value.strip()


class ResetLocalPassword(StrictModel):
    revision: int = Field(ge=1)
