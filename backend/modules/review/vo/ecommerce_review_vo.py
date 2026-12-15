"""电商核对列表及明细的只读响应。"""

from backend.core.dto import StrictModel


class EcommerceReviewSummary(StrictModel):
    id: str
    containerNo: str
    declarationNo: str
    title: str
    sourceVersion: str
    loadingDate: str | None
    orderCount: int
    purchaseLineCount: int


class EcommerceReviewCounts(StrictModel):
    all: int
    generated: int
    pending: int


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
    supplier: str
    packingLineId: str


class EcommerceContractRef(StrictModel):
    orderId: str
    taskId: str
    filename: str
    number: str
    lineNos: list[str]


class EcommerceReviewPurchaseGroup(EcommerceReviewPurchaseLine):
    contract: EcommerceContractRef | None = None
    members: list[EcommerceReviewPurchaseLine]


class EcommerceReviewDeclarationLine(EcommerceReviewLine):
    lineNo: str
    purchases: list[EcommerceReviewPurchaseGroup]


class EcommerceReviewDetail(StrictModel):
    lines: list[EcommerceReviewDeclarationLine]
    unlinked: list[EcommerceReviewPurchaseLine]
    notice: str | None = None
