"""任务详情的进项发票文件展示结构。"""

from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel

from .capability import Capability


class TaskInvoiceFile(StrictModel):
    invoiceId: str
    invoiceNumber: str
    recordNumber: str
    orderNumbers: list[str]
    orderIds: list[str] = Field(default_factory=list)
    uploaded: bool
    filename: str = ""
    archivePath: str | None = None
    uploadedAt: str | None = None
    uploadedBy: str = ""


class TaskInvoiceOrder(StrictModel):
    orderId: str
    orderNumber: str
    recordNumber: str
    invoices: list[TaskInvoiceFile] = Field(default_factory=list)


class TaskInvoiceFiles(StrictModel):
    items: list[TaskInvoiceFile]
    orders: list[TaskInvoiceOrder] = Field(default_factory=list)
    pendingCount: int
    summary: str
    archiveStatus: Literal["unmatched", "missing", "ready"] = "unmatched"
    archiveStatusLabel: str = "待比对关联"
    upload: Capability
