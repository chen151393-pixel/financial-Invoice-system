"""电商报关与子采购核对查询。"""

from datetime import date
from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel
from backend.core.search_terms import SearchText

EcommerceReviewFilter = Literal["all", "generated", "pending"]


class EcommerceReviewQuery(StrictModel):
    documentNo: SearchText = ""
    declarantName: SearchText = ""
    supplierName: SearchText = ""
    purchaseOrderNo: SearchText = ""
    startDate: date | None = Field(default=None, strict=False)
    endDate: date | None = Field(default=None, strict=False)
    status: EcommerceReviewFilter = "all"
    page: int = Field(default=1, ge=1)
    pageSize: Literal[10, 20, 50] = 20
