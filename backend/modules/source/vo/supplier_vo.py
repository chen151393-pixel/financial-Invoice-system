"""手工电商供应商主档响应。"""

from backend.core.dto import StrictModel


class SupplierSaved(StrictModel):
    supplierId: int
    name: str
    revision: int
    businessLine: str = "ecommerce"
