"""采购合同印章上传。"""

from pydantic import Field, field_validator

from backend.core.dto import StrictModel

MAX_BYTES = 2 * 1024 * 1024


class SaveContractStamp(StrictModel):
    title: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=0)
    content: str = Field(min_length=1, max_length=4 * ((MAX_BYTES + 2) // 3))

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value):
        return value.strip() if isinstance(value, str) else value
