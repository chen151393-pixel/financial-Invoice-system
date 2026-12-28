"""应收看板响应；金额为两位小数字符串，应开缺失的任务只计件数（unknown）。"""

from typing import Literal

from pydantic import Field

from backend.core.dto import StrictModel

from .capability import Capability


class RecoverySummary(StrictModel):
    tasks: int
    suppliers: int
    amount: str
    unknown: int


class RecoveryCollected(RecoverySummary):
    rate: float | None = None


class RecoveryOutstanding(RecoverySummary):
    daysLeft: int | None = None


class RecoveryOverdue(RecoverySummary):
    longOverdue: int
    months: list[str]


class RecoveryCards(StrictModel):
    due: RecoverySummary
    collected: RecoveryCollected
    outstanding: RecoveryOutstanding
    overdue: RecoveryOverdue


class RecoveryMonth(StrictModel):
    month: str
    label: str
    dueDate: str
    state: str
    tasks: int
    collected: int
    rate: float | None = None
    expected: str
    collectedAmount: str
    outstandingAmount: str
    unknown: int


class RecoveryBuyer(StrictModel):
    memberId: str
    name: str
    tasks: int
    outstanding: int
    rate: float | None = None


class RecoveryShare(StrictModel):
    supplierId: int | None = None
    name: str
    amount: str
    share: float | None = None


class RecoveryConcentration(StrictModel):
    amount: str
    suppliers: int
    top: list[RecoveryShare]
    topAmount: str
    topShare: float | None = None
    restSuppliers: int
    restAmount: str
    restShare: float | None = None


class RecoveryTask(StrictModel):
    businessLine: Literal["trade", "ecommerce"] = "trade"
    taskId: str
    recordNo: str
    containerNo: str = ""
    orders: list[str]
    expected: str | None = None
    received: str | None = None
    outstanding: str | None = None
    exportDate: str
    approvedOn: str | None = None
    # 旧看板客户端的日期字段别名；一版本后移除，不表示供应商实际通知时间。
    notifiedOn: str | None = None
    dueDate: str
    collected: bool
    node: str
    nodeLabel: str


class RecoveryGroup(StrictModel):
    businessLine: Literal["trade", "ecommerce"] = "trade"
    key: str
    supplierId: int | None = None
    supplierName: str
    companyId: int | None = None
    companyName: str
    memberId: str
    memberName: str
    tasks: int
    amount: str
    unknown: int
    exportDate: str
    approvedOn: str | None = None
    notifiedOn: str | None = None
    dueDate: str
    daysLeft: int | None = None
    items: list[RecoveryTask]


class RecoveryList(StrictModel):
    view: str
    summary: RecoverySummary
    items: list[RecoveryGroup]
    total: int
    page: int
    pageSize: int
    pages: int


class RecoveryOption(StrictModel):
    id: str
    name: str


class RecoveryOptions(StrictModel):
    buyers: list[RecoveryOption]
    companies: list[RecoveryOption]
    months: list[RecoveryOption]


class RecoveryUnclassified(StrictModel):
    tasks: int = 0
    reason: str = ""


class RecoveryBoard(StrictModel):
    businessLine: Literal["all", "trade", "ecommerce"] = "trade"
    availability: Capability = Field(
        default_factory=lambda: Capability(allowed=True, reason="当前为外贸任务。")
    )
    today: str
    month: str
    monthLabel: str
    dueDate: str | None = None
    defaultMonth: str
    unclassified: RecoveryUnclassified = Field(default_factory=RecoveryUnclassified)
    # 当前条件在全部出口月份命中的任务数，不受所选月份和卡片影响；用于提示其他范围有结果
    matchedTasks: int = 0
    cards: RecoveryCards
    months: list[RecoveryMonth]
    recentRate: float | None = None
    buyers: list[RecoveryBuyer]
    concentration: RecoveryConcentration
    list: RecoveryList
    options: RecoveryOptions


class RecoveryExport(StrictModel):
    filename: str
    content: str
    count: int
    excludedTasks: int = 0
    notice: str = ""
