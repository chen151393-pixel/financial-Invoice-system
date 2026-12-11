"""人工供应商主档输入；业务线取路由，不接受伪造 NS 身份或操作者。"""

from typing import Annotated

from pydantic import Field, StringConstraints

from backend.core.dto import StrictModel


class SupplierSave(StrictModel):
    supplierId: int | None = Field(default=None, ge=1)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    revision: int = Field(default=0, ge=0)
