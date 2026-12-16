"""独立账号生命周期请求。"""

from typing import Literal

from pydantic import Field, ValidationError, field_validator
from pydantic_core import PydanticCustomError

from backend.core.dto import StrictModel


class LocalAccountPassword(StrictModel):
    password: str = Field(max_length=128, repr=False)
    confirmation: str = Field(max_length=128, repr=False)


class CreateLocalAccount(LocalAccountPassword):
    username: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9._-]{2,47}$")
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=40)
    accessLines: list[Literal["trade", "ecommerce"]] = Field(default_factory=list, max_length=2)

    @field_validator("username", mode="wrap")
    @classmethod
    def check_username(cls, value, validate):
        try:
            return validate(value)
        except ValidationError:
            raise PydanticCustomError(
                "local_account_username",
                "用户名须为 3–48 个字符，以英文字母开头，仅可包含英文字母、数字、点、下划线和连字符",
            ) from None

    @field_validator("name")
    @classmethod
    def check_name(cls, value):
        if not value.strip() or not value.isprintable():
            raise ValueError("请输入有效的显示姓名")
        return value.strip()


class ResetLocalPassword(LocalAccountPassword):
    revision: int = Field(ge=1)
