"""电商报关与子采购核对查询。"""

from datetime import date
from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel
from backend.core.search_terms import SearchText

EcommerceReviewFilter = Literal[
    "all",
    "generated",
    "pending",
    "waiting_review",
    "waiting_customs",
    "waiting_finance",
    "finance_supplement",
    "anomaly",
    "unit_mismatch",
    "auto",
    "customs_approved",
    "finance_approved",
    "approved_this_month",
    "task_created",
]


class EcommerceFinanceRequest(StrictModel):
    token: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str = Field(default="", max_length=300)


class EcommerceReviewQuery(StrictModel):
    documentNo: SearchText = ""
    containerNo: SearchText = ""
    declarantName: SearchText = ""
    supplierName: SearchText = ""
    purchaseOrderNo: SearchText = ""
    startDate: date | None = Field(default=None, strict=False)
    endDate: date | None = Field(default=None, strict=False)
    status: EcommerceReviewFilter = "all"
    page: int = Field(default=1, ge=1)
    pageSize: Literal[10, 20, 50] = 20
