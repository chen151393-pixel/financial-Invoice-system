"""任务详情的进项发票文件展示结构。"""

from backend.core.dto import StrictModel

from .capability import Capability


class TaskInvoiceFile(StrictModel):
    invoiceId: str
    invoiceNumber: str
    recordNumber: str
    orderNumbers: list[str]
    uploaded: bool
    filename: str = ""
    archivePath: str | None = None
    uploadedAt: str | None = None
    uploadedBy: str = ""


class TaskInvoiceFiles(StrictModel):
    items: list[TaskInvoiceFile]
    pendingCount: int
    summary: str
    upload: Capability
