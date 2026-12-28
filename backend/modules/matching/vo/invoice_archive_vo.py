"""自动归档处理列表：状态文字与能否重新归档均由后端给出。"""

from backend.core.dto import StrictModel

from .matching_vo import Capability


class InvoiceArchiveRow(StrictModel):
    id: str
    invoiceId: str
    number: str
    seller: str
    date: str | None
    state: str
    stateLabel: str
    attempts: int
    reason: str
    nextAttemptAt: str | None
    updatedAt: str
    retry: Capability


class InvoiceArchiveList(StrictModel):
    enabled: bool
    notice: str
    counts: dict[str, int]
    rows: list[InvoiceArchiveRow]
    total: int
    page: int
    pageSize: int
    pages: int
