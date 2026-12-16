"""供应商人员关联响应；当前负责人、未来变更与历史快照明确区分。"""

from pydantic import Field

from backend.core.dto import StrictModel

from .capability import Capability


class OwnerVersion(StrictModel):
    id: str
    memberId: str
    memberName: str
    effectiveDate: str
    revision: int
    reason: str
    actor: str
    createdAt: str
    purchaseTitle: str | None = None
    enabled: bool = True


class OwnerItem(StrictModel):
    businessLine: str = "trade"
    supplierId: int
    supplierName: str
    nsInternalId: str
    account: str
    revision: int
    groupBound: bool
    current: OwnerVersion | None = None
    scheduled: list[OwnerVersion] = Field(default_factory=list)
    status: str
    purchaseTitle: str | None = None


class OwnerCounts(StrictModel):
    all: int = 0
    assigned: int = 0
    unassigned: int = 0
    bound: int = 0
    unbound: int = 0


class OwnerList(StrictModel):
    items: list[OwnerItem]
    total: int
    page: int
    pageSize: int
    pages: int
    today: str
    counts: OwnerCounts


class OwnerOption(StrictModel):
    id: int
    name: str
    account: str = ""


class OwnerOptions(StrictModel):
    businessLine: str = "trade"
    transfer: Capability = Field(
        default_factory=lambda: Capability(allowed=True, reason="可显式交接未完成任务")
    )
    suppliers: list[OwnerOption]
    members: list[OwnerOption]
    today: str


class OwnerMemberOptions(StrictModel):
    items: list[OwnerOption]


class OwnerHistory(StrictModel):
    items: list[OwnerVersion]


class OwnerImpact(StrictModel):
    pairCount: int
    openTaskCount: int
    transferAllowed: bool
    transferReason: str
    memberName: str
    effectiveDate: str
    previewToken: str


class OwnerSaved(StrictModel):
    saved: int
    transferredTasks: int
