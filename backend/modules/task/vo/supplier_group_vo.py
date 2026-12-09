"""供应商群配置响应。"""

from pydantic import Field

from backend.core.dto import StrictModel

from .capability import Capability
from .supplier_owner_vo import OwnerItem, OwnerOption


class GroupItem(StrictModel):
    groupName: str
    chatId: str
    employee: str
    userid: str


class GroupBinding(GroupItem):
    account: str
    supplierId: str
    supplierName: str
    revision: int
    enabled: bool
    updatedAt: str


class GroupList(StrictModel):
    items: list[GroupBinding]
    total: int
    page: int
    pageSize: int
    pages: int
    manage: Capability


class SupplierItem(StrictModel):
    account: str
    supplierId: str
    supplierName: str


class SupplierOption(SupplierItem):
    binding: GroupBinding | None = None


class SupplierList(StrictModel):
    items: list[SupplierOption]
    total: int
    page: int
    pageSize: int
    pages: int


class SupplierNotify(StrictModel):
    """是否开启供应商通知；关闭后财务审核通过不生成该供应商的开票任务。"""

    enabled: bool
    revision: int
    updatedBy: str = ""
    updatedAt: str | None = None


class SupplierProcurement(StrictModel):
    companyId: int
    companyName: str
    binding: GroupBinding | None = None
    notify: SupplierNotify
    inherited: bool = False


class SupplierProfile(SupplierOption):
    businessLine: str = "trade"
    masterRevision: int = 1
    owners: list[OwnerItem] = Field(default_factory=list)
    procurements: list[SupplierProcurement] = Field(default_factory=list)
    ownerStatus: str = "unassigned"
    nsInternalId: str
    notify: SupplierNotify


class SupplierProfileList(StrictModel):
    # 当前业务线已出现的采购抬头；不随供应商筛选或分页变化。
    ownerCompanies: list[OwnerOption] = Field(default_factory=list)
    items: list[SupplierProfile]
    total: int
    page: int
    pageSize: int
    pages: int
    manage: Capability
    bulkOwners: Capability
    # 档案概况（不受关键字与状态筛选影响）：all 全部、bound 已绑定开票群、unbound 未绑定、notifyOff 已关闭通知
    counts: dict[str, int]


class WecomGroupItem(GroupItem):
    matchReason: str = ""
    memberCount: int
    createdAt: str | None


class WecomGroupList(StrictModel):
    directoryUpdatedAt: str | None = None
    directoryStale: bool = False
    directoryRefreshing: bool = False
    directoryRefreshError: str = ""
    directoryHasSnapshot: bool = False
    directoryState: str = "queued"
    directoryDiscovered: int = 0
    directoryCompleted: int = 0
    directoryTotal: int | None = None
    directoryPercent: int | None = None
    unavailableCount: int
    items: list[WecomGroupItem]
    total: int
    page: int
    pageSize: int
    pages: int
