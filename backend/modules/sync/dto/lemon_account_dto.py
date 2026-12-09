"""本地账套导入校验：整批拒绝重复编号和不完整抬头。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LemonAccount(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    asid: str = Field(pattern=r"^[0-9]{1,32}$")
    name: str = Field(min_length=1, max_length=255)
    edition: Literal["professional", "free"]


class LemonAccountImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accounts: list[LemonAccount] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def unique_accounts(self):
        if len({row.asid for row in self.accounts}) != len(self.accounts):
            raise ValueError("同一批次账套编号不能重复")
        return self
