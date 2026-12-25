"""电商核对列表及明细的只读响应。"""

from pydantic import Field

from backend.core.dto import StrictModel

from .approval_progress_vo import ApprovalProgress


class EcommerceReviewSummary(StrictModel):
    id: str
    containerNo: str
    declarationNo: str
    title: str
    sourceVersion: str
    loadingDate: str | None
    orderCount: int
    purchaseLineCount: int
    approvalProgress: ApprovalProgress
    anomalyReason: str = ""


class EcommerceReviewCounts(StrictModel):
    all: int
    generated: int
    pending: int
    waiting_review: int
    waiting_customs: int
    waiting_finance: int
    finance_supplement: int
    anomaly: int
    unit_mismatch: int
    auto: int
    customs_approved: int
    finance_approved: int
    approved_this_month: int
    task_created: int


class EcommerceReviewPage(StrictModel):
    items: list[EcommerceReviewSummary]
    counts: EcommerceReviewCounts
    total: int
    page: int
    pages: int
    pageSize: int


class EcommerceReviewLine(StrictModel):
    id: str
    itemCode: str
    name: str
    model: str
    quantity: str | None
    unit: str
    unitPrice: str | None
    amount: str | None
    currency: str


class EcommerceReviewPurchaseLine(EcommerceReviewLine):
    orderNo: str
    purchaseOrderNos: list[str] = Field(default_factory=list)
    supplier: str
    packingLineId: str


class EcommerceContractRef(StrictModel):
    orderId: str
    filename: str
    number: str
    lineNos: list[str]


class EcommerceReviewPurchaseGroup(EcommerceReviewPurchaseLine):
    contract: EcommerceContractRef | None = None
    members: list[EcommerceReviewPurchaseLine]


class EcommerceReviewDeclarationLine(EcommerceReviewLine):
    lineNo: str
    sku: str
    purchases: list[EcommerceReviewPurchaseGroup]


class EcommerceFinanceReview(StrictModel):
    allowed: bool
    reason: str
    # 历史单审任务的补审：待补审时为 true，补审通过后仍保留标记以便追溯
    supplement: bool = False
    token: str = ""
    approvedBy: str = ""
    approvedAt: str = ""
    note: str = ""


class EcommerceReviewDetail(StrictModel):
    finance: EcommerceFinanceReview
    lines: list[EcommerceReviewDeclarationLine]
    unlinked: list[EcommerceReviewPurchaseLine]
    notice: str | None = None
