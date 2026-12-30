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
    invoiceDate: str | None = None
    # 整张发票的价税合计；一票多单时不等于某张子采购单的已收金额
    amount: str | None = None
    currency: str = ""
    uploaded: bool
    # 查看原件时回传：文件记录及其所属任务；尚未归档时为空
    fileId: str | None = None
    taskId: str | None = None
    filename: str = ""
    archivePath: str | None = None
    uploadedAt: str | None = None
    uploadedBy: str = ""


class TaskInvoiceOrder(StrictModel):
    orderId: str
    orderNumber: str
    recordNumber: str
    taskId: str = ""
    # 本任务内该子采购单各行的收票汇总；任一应开金额缺失时应开与待收为空
    expectedAmount: str | None = None
    receivedAmount: str | None = None
    outstandingAmount: str | None = None
    currency: str = ""
    receiptStatus: Literal["", "open", "partial", "received", "closed", "review", "superseded"] = ""
    receiptStatusLabel: str = ""
    invoices: list[TaskInvoiceFile] = Field(default_factory=list)


class TaskInvoiceFiles(StrictModel):
    items: list[TaskInvoiceFile]
    orders: list[TaskInvoiceOrder] = Field(default_factory=list)
    pendingCount: int
    summary: str
    archiveStatus: Literal["unmatched", "missing", "ready"] = "unmatched"
    archiveStatusLabel: str = "待比对关联"
    upload: Capability
