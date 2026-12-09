"""只接收负责业务；岗位由后端从飞书部门判定。"""

from typing import Literal

from pydantic import Field, model_validator

from backend.core.dto import StrictModel


class UserBusinessSave(StrictModel):
    businessLines: list[Literal["trade", "ecommerce"]] | None = Field(default=None, max_length=2)
    # 兼容上一版请求一个版本；不得同时设置两种岗位，保存时仍核对飞书部门。
    purchase: list[Literal["trade", "ecommerce"]] | None = Field(default=None, max_length=2)
    finance: list[Literal["trade", "ecommerce"]] | None = Field(default=None, max_length=2)
    revision: int = Field(ge=0)

    @model_validator(mode="after")
    def unique_lines(self):
        values = [value for value in (self.businessLines, self.purchase, self.finance) if value is not None]
        if not values:
            raise ValueError("请提交负责业务")
        if self.businessLines is not None and (self.purchase is not None or self.finance is not None):
            raise ValueError("不能混用新旧分工字段")
        if self.purchase and self.finance:
            raise ValueError("同一成员不能同时负责采购和财务")
        if any(len(set(value)) != len(value) for value in values):
            raise ValueError("负责业务不能重复选择")
        return self
