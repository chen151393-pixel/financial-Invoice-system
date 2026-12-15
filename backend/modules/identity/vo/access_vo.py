"""权限管理页响应。"""

from pydantic import Field

from backend.core.dto import StrictModel

from .session_vo import RoleItem


class DepartmentItem(StrictModel):
    id: int
    openDepartmentId: str
    name: str
    path: str
    # 是否被直接选为同步范围；covered 表示因上级部门被选中而在范围内
    inScope: bool
    covered: bool
    roles: list[str]


class UserDeletionAction(StrictModel):
    allowed: bool
    reason: str | None
    requestId: str | None


class UserDeletionResult(StrictModel):
    deleted: bool


class UserItem(StrictModel):
    localUsername: str | None = None
    resetRevision: int | None = None
    temporaryUntil: str | None = None
    id: int
    name: str
    departments: list[str]
    active: bool
    enabled: bool
    directoryActive: bool
    inactiveReason: str | None
    deletion: UserDeletionAction | None
    customRoles: bool
    personalRoles: list[str]
    roles: list[str]
    # UTC 时间，ISO 8601 带 Z
    lastLoginAt: str | None
    dutyType: str | None = None
    dutyLabel: str = "未匹配"
    accessLines: list[str] = Field(default_factory=list)
    businessLines: list[str] = Field(default_factory=list)
    purchaseBusinessLines: list[str] = Field(default_factory=list)
    financeBusinessLines: list[str] = Field(default_factory=list)


class SyncRun(StrictModel):
    id: int
    trigger: str
    status: str
    departments: int
    usersAdded: int
    usersUpdated: int
    usersDeactivated: int
    error: str | None
    startedAt: str
    finishedAt: str | None


class DirectoryGroup(StrictModel):
    key: str
    label: str
    departmentIds: list[int]


class AccessOverview(StrictModel):
    canCreateAccount: bool
    feishuConfigured: bool
    roles: list[RoleItem]
    departments: list[DepartmentItem]
    # 本部门或下级部门有已导入员工；包含未启用、已停用账号，与人员列表口径一致。
    importedDepartments: list[DepartmentItem]
    directoryGroups: list[DirectoryGroup]
    users: list[UserItem]
    lastSync: SyncRun | None


class UserList(StrictModel):
    items: list[UserItem]
    total: int
    page: int
    pageSize: int
    pageCount: int
