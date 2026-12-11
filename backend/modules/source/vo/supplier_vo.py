"""外贸与电商手工供应商主档响应。"""

from typing import Literal

from backend.core.dto import StrictModel


class SupplierSaved(StrictModel):
    supplierId: int
    name: str
    revision: int
    businessLine: Literal["trade", "ecommerce"] = "ecommerce"
